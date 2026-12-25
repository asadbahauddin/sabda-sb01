"""Uji unit kata panggil dan pemotong ucapan (tanpa model: VAD diganti detektor energi)."""
import numpy as np
import pytest

from sabda_voice import kata_panggil
from sabda_voice.pemotong import SR, Pemotong


@pytest.mark.parametrize("teks, dipanggil, perintah", [
    ("Sabda, antarkan dokumen ke Pak Umam.", True, "antarkan dokumen ke Pak Umam"),
    ("sabdah tolong berhenti", True, "tolong berhenti"),
    ("Halo Sapda kembali ke base", True, "kembali ke base"),
    ("antarkan dokumen ke pak umam", False, "antarkan dokumen ke pak umam"),
    ("saya mau bawa surat ke sabda nanti", False, "saya mau bawa surat ke sabda nanti"),
    ("", False, ""),
])
def test_kata_panggil(teks, dipanggil, perintah):
    assert kata_panggil.pisahkan(teks) == (dipanggil, perintah)


def vad_energi(audio):
    """VAD tiruan: blok 32 ms dengan RMS > 0,05 dianggap ucapan; gabung celah < 300 ms."""
    n = 512
    aktif = [np.sqrt(np.mean(audio[i:i + n] ** 2)) > 0.05 for i in range(0, len(audio) - n + 1, n)]
    ts, mulai, terakhir = [], None, None
    for k, a in enumerate(aktif):
        if a:
            if mulai is None:
                mulai = k * n
            elif (k * n) - terakhir > int(0.3 * SR):
                ts.append({"start": mulai, "end": terakhir})
                mulai = k * n
            terakhir = (k + 1) * n
    if mulai is not None:
        ts.append({"start": mulai, "end": terakhir})
    return ts


def nada(detik):
    t = np.arange(int(detik * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)


def hening(detik):
    return np.zeros(int(detik * SR), dtype=np.float32)


def alirkan(p, audio):
    keluar = []
    for i in range(0, len(audio), 512):
        keluar += p.masukkan(audio[i:i + 512])
    return keluar + p.selesaikan()


def test_dua_ucapan_terpisah():
    audio = np.concatenate([hening(1), nada(1.0), hening(1.2), nada(0.8), hening(1.0)])
    u = alirkan(Pemotong(vad_energi), audio)
    assert len(u) == 2
    assert abs(len(u[0]) / SR - (1.0 + 0.6)) < 0.15  # ucapan + pra/pasca 0,3 s
    assert abs(len(u[1]) / SR - (0.8 + 0.6)) < 0.15


def test_jeda_pendek_tetap_satu_ucapan():
    audio = np.concatenate([hening(0.5), nada(0.7), hening(0.35), nada(0.7), hening(1.0)])
    assert len(alirkan(Pemotong(vad_energi), audio)) == 1


def test_bunyi_terlalu_pendek_diabaikan():
    audio = np.concatenate([hening(1), nada(0.15), hening(1.5)])
    assert alirkan(Pemotong(vad_energi), audio) == []


def test_ucapan_panjang_dipotong_paksa():
    audio = np.concatenate([nada(12), hening(1)])
    u = alirkan(Pemotong(vad_energi, maks_ucapan_s=8.0), audio)
    assert len(u) == 2 and len(u[0]) / SR <= 8.6


def test_hening_tidak_menumpuk():
    p = Pemotong(vad_energi)
    for _ in range(200):
        p.masukkan(hening(0.1))
    assert len(p.buf) <= int(1.3 * SR)
