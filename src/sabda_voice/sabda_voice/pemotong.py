"""Pemotong ucapan (endpointing) berbasis VAD untuk aliran audio 16 kHz.

Audio dimasukkan sepotong-sepotong lewat `masukkan()`. Setiap `langkah_s` detik audio baru,
VAD (Silero, lewat fungsi `vad_fn`) dijalankan pada penyangga. Satu ucapan dianggap selesai
bila setelah ucapan terakhir ada hening >= `hening_s`. Fungsi VAD disuntikkan agar modul ini
bisa diuji tanpa model.

vad_fn(audio float32) -> list[{"start": sampel, "end": sampel}]
"""
from __future__ import annotations

from typing import Callable

import numpy as np

SR = 16000


class Pemotong:
    def __init__(self, vad_fn: Callable, sr: int = SR, hening_s: float = 0.6,
                 min_ucapan_s: float = 0.4, maks_ucapan_s: float = 8.0,
                 pra_s: float = 0.3, langkah_s: float = 0.25, simpan_idle_s: float = 1.0):
        self.vad_fn = vad_fn
        self.sr = sr
        self.hening = int(hening_s * sr)
        self.min_ucapan = int(min_ucapan_s * sr)
        self.maks_ucapan = int(maks_ucapan_s * sr)
        self.pra = int(pra_s * sr)
        self.langkah = int(langkah_s * sr)
        self.simpan_idle = int(simpan_idle_s * sr)
        self.reset()

    def reset(self):
        self.buf = np.zeros(0, dtype=np.float32)
        self._baru = 0
        self.sedang_bicara = False

    def masukkan(self, potongan: np.ndarray) -> list[np.ndarray]:
        """Tambahkan audio; kembalikan daftar ucapan yang selesai (bisa kosong)."""
        self.buf = np.concatenate([self.buf, potongan.astype(np.float32)])
        self._baru += len(potongan)
        hasil = []
        while self._baru >= self.langkah:
            self._baru -= self.langkah
            u = self._periksa()
            if u is not None:
                hasil.append(u)
        return hasil

    def selesaikan(self) -> list[np.ndarray]:
        """Akhir aliran: keluarkan ucapan yang masih tertahan."""
        u = self._periksa(akhir=True)
        self.reset()
        return [u] if u is not None else []

    def _potong(self, mulai: int, akhir: int) -> np.ndarray | None:
        a = max(0, mulai - self.pra)
        b = min(len(self.buf), akhir + self.pra)
        ucapan = self.buf[a:b].copy()
        self.buf = self.buf[akhir:]
        self.sedang_bicara = False
        return ucapan if akhir - mulai >= self.min_ucapan else None

    def _periksa(self, akhir: bool = False) -> np.ndarray | None:
        ts = self.vad_fn(self.buf) if len(self.buf) else []
        if not ts:
            self.sedang_bicara = False
            if len(self.buf) > self.simpan_idle:  # buang hening lama, simpan ekor untuk awal ucapan
                self.buf = self.buf[-self.simpan_idle:]
            return None
        self.sedang_bicara = True
        mulai, selesai = ts[0]["start"], ts[-1]["end"]
        if akhir or len(self.buf) - selesai >= self.hening:
            return self._potong(mulai, selesai)
        if len(self.buf) - mulai >= self.maks_ucapan:  # terlalu panjang: potong paksa
            return self._potong(mulai, len(self.buf))
        return None
