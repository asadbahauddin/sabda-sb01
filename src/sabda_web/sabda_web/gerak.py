"""Gerak terukur & kalibrasi roda (logika murni, tanpa ROS: bisa diuji dengan motor simulasi).

Konvensi
- "Maju" = arah positif tiap roda. Dilihat dari LUAR robot: roda kiri maju = CCW, roda kanan maju = CW.
- Hubungan perintah/encoder mentah dengan arah maju disimpan di kalibrasi:
    pwm_mentah = tanda_motor * pwm_maju        tick_maju = tanda_enc * tick_mentah
  (didapat dari "Cek arah"). CPR = tick per 1 putaran roda (diukur dengan garis di roda).
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

RODA = ("l", "r")

# jenis gerak -> putaran roda (arah maju) per 1 "putaran" yang diminta
GERAK = {
    "kiri_cw":     (-1, 0),   # kiri dilihat dari luar: CW = mundur
    "kiri_ccw":    (+1, 0),
    "kanan_cw":    (0, +1),   # kanan dilihat dari luar: CW = maju
    "kanan_ccw":   (0, -1),
    "maju":        (+1, +1),
    "mundur":      (-1, -1),
    "belok_kiri":  (-1, +1),  # putar di tempat
    "belok_kanan": (+1, -1),
}


@dataclass
class Kalibrasi:
    cpr: dict = field(default_factory=lambda: {"l": None, "r": None})
    tanda_motor: dict = field(default_factory=lambda: {"l": 1, "r": 1})
    tanda_enc: dict = field(default_factory=lambda: {"l": 1, "r": 1})
    arah_dicek: dict = field(default_factory=lambda: {"l": False, "r": False})

    @classmethod
    def muat(cls, path: Path) -> "Kalibrasi":
        k = cls()
        try:
            d = json.loads(path.read_text())
            for nama in ("cpr", "tanda_motor", "tanda_enc", "arah_dicek"):
                getattr(k, nama).update({r: d[nama][r] for r in RODA if r in d.get(nama, {})})
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return k

    def simpan(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2))
        tmp.replace(path)

    def maju(self, mentah: dict) -> dict:
        """tick mentah -> tick arah maju."""
        return {r: self.tanda_enc[r] * mentah[r] for r in RODA}

    def ke_mentah(self, pwm_maju: dict) -> dict:
        return {r: int(round(self.tanda_motor[r] * pwm_maju[r])) for r in RODA}


def tanda_dari_uji(maju_terlihat: bool, delta_tick_mentah: int) -> tuple[int, int]:
    """Hasil "Cek arah": PWM mentah positif diberikan, user melihat roda maju/mundur, encoder berubah delta.
    Kembalikan (tanda_motor, tanda_enc)."""
    tm = 1 if maju_terlihat else -1
    te = (1 if delta_tick_mentah > 0 else -1) * tm
    return tm, te


@dataclass
class Opsi:
    kecepatan_pm: int = 200       # duty puncak (per mil)
    duty_min_pm: int = 70         # duty terkecil yang masih memutar roda (melawan gesekan)
    zona_lambat: float = 0.25     # putaran sebelum target mulai melambat
    akselerasi_s: float = 0.5     # waktu naik dari duty_min ke kecepatan
    kp_sinkron: float = 4.0       # koreksi selisih kemajuan kiri-kanan (0 = tanpa sinkron)
    toleransi_tick: int = 2


class GerakTerukur:
    """Pengontrol posisi sederhana: naik pelan, melambat dekat target, berhenti per roda; opsional sinkron."""

    def __init__(self, jenis: str, putaran: float, kal: Kalibrasi, mentah_awal: dict,
                 opsi: Opsi | None = None, sinkron: bool = True):
        if jenis not in GERAK:
            raise ValueError(f"jenis gerak tidak dikenal: {jenis}")
        if putaran <= 0:
            raise ValueError("jumlah putaran harus > 0")
        self.jenis, self.putaran, self.kal = jenis, float(putaran), kal
        self.opsi = opsi or Opsi()
        self.sinkron = sinkron
        arah = dict(zip(RODA, GERAK[jenis]))
        self.aktif = [r for r in RODA if arah[r] != 0]
        for r in self.aktif:
            if not kal.cpr.get(r):
                raise ValueError(f"CPR roda {'kiri' if r == 'l' else 'kanan'} belum dikalibrasi")
        self.arah = arah
        self.target = {r: int(round(arah[r] * self.putaran * kal.cpr[r])) if arah[r] else 0 for r in RODA}
        self.awal = kal.maju(mentah_awal)
        self.t0 = time.monotonic()
        self.selesai_roda = {r: r not in self.aktif for r in RODA}

    def posisi(self, mentah: dict) -> dict:
        m = self.kal.maju(mentah)
        return {r: m[r] - self.awal[r] for r in RODA}

    def langkah(self, mentah: dict, sekarang: float | None = None) -> tuple[dict, bool]:
        """Dari tick mentah terbaru -> (pwm_mentah {l,r}, semua_selesai)."""
        o = self.opsi
        t = (sekarang if sekarang is not None else time.monotonic()) - self.t0
        pos = self.posisi(mentah)
        sisa = {r: abs(self.target[r]) - self.arah[r] * pos[r] if r in self.aktif else 0 for r in RODA}
        kemajuan = {r: (self.arah[r] * pos[r] / abs(self.target[r])) if r in self.aktif else 1.0 for r in RODA}
        naik = min(1.0, t / o.akselerasi_s) if o.akselerasi_s > 0 else 1.0
        dasar = o.duty_min_pm + (o.kecepatan_pm - o.duty_min_pm) * naik
        pwm = {"l": 0.0, "r": 0.0}
        for r in self.aktif:
            if self.selesai_roda[r] or sisa[r] <= o.toleransi_tick:
                self.selesai_roda[r] = True
                continue
            zona = o.zona_lambat * self.kal.cpr[r]
            u = dasar * min(1.0, sisa[r] / zona) if zona > 0 else dasar
            pwm[r] = max(o.duty_min_pm, u)
        if self.sinkron and o.kp_sinkron and len(self.aktif) == 2 and not any(self.selesai_roda.values()):
            e = kemajuan["l"] - kemajuan["r"]            # >0: kiri lebih dulu -> kiri dikurangi
            koreksi = o.kp_sinkron * e * dasar
            pwm["l"] = max(o.duty_min_pm, pwm["l"] - koreksi)
            pwm["r"] = max(o.duty_min_pm, pwm["r"] + koreksi)
        pwm_maju = {r: self.arah[r] * min(o.kecepatan_pm, pwm[r]) for r in RODA}
        return self.kal.ke_mentah(pwm_maju), all(self.selesai_roda.values())

    def hasil(self, mentah: dict) -> dict:
        pos = self.posisi(mentah)
        h = {"jenis": self.jenis, "putaran": self.putaran, "sinkron": self.sinkron,
             "durasi_s": round(time.monotonic() - self.t0, 2), "roda": {}}
        for r in RODA:
            if r not in self.aktif:
                continue
            cpr = self.kal.cpr[r]
            err = pos[r] - self.target[r]
            h["roda"][r] = {"target": self.target[r], "tercapai": pos[r], "error_tick": err,
                            "error_deg": round(err / cpr * 360, 1), "putaran": round(pos[r] / cpr, 3)}
        if len(self.aktif) == 2:
            pl, pr = (abs(pos[r]) / self.kal.cpr[r] for r in RODA)
            h["selisih_putaran"] = round(pl - pr, 4)
            h["selisih_deg"] = round((pl - pr) * 360, 1)
        return h
