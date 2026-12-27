"""Tegangan aki saat robot pertama hidup + riwayat sesi (satu sesi = satu kali boot Pi).

- Sesi dikenali dari boot_id kernel: restart layanan web di boot yang sama tidak membuat sesi baru,
  jadi tegangan awal tetap tegangan saat Pi menyala.
- Tegangan awal = rata-rata AWAL_S detik pertama pembacaan valid saat motor diam (beban ringan).
- Sesi yang belum ditutup rapi saat boot berikutnya dimulai ditandai 'putus' (biasanya LVD memutus
  daya karena aki habis). Shutdown normal ditandai 'shutdown'.
- Jam mulai dihitung ulang dari uptime tiap penyimpanan, supaya tetap benar setelah jam Pi
  tersinkron NTP (Pi tanpa baterai RTC bisa salah jam sesaat setelah boot).
"""
from __future__ import annotations

import csv
import time
from pathlib import Path

AWAL_S = 10.0
SIMPAN_S = 60.0
MAKS_BARIS = 300
KOLOM = ["boot_id", "mulai", "v_awal", "awal_uptime_s", "v_akhir", "v_min", "terakhir", "durasi_s", "status"]


def _jam(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


class SesiAki:
    def __init__(self, path: Path, boot_id: str, uptime_s: float, wall: float):
        self.path = path
        self.rows: list[dict] = []
        self._buf: list[float] = []
        self._buf_t0 = None
        self._t_simpan = None
        try:
            with path.open(newline="") as f:
                self.rows = [r for r in csv.DictReader(f)]
        except OSError:
            pass
        cur = next((r for r in self.rows if r.get("boot_id") == boot_id), None)
        for r in self.rows:
            if r is not cur and r.get("status") == "berjalan":
                r["status"] = "putus"
        if cur is None:
            cur = {k: "" for k in KOLOM}
            cur.update(boot_id=boot_id, status="berjalan")
            self.rows.append(cur)
        else:
            cur["status"] = "berjalan"       # layanan web di-restart pada boot yang sama
        self.cur = cur
        self._isi_waktu(uptime_s, wall)
        self.simpan()

    # ------------------------------------------------------------------ data
    def _isi_waktu(self, uptime_s: float, wall: float):
        self.cur["mulai"] = _jam(wall - uptime_s)
        self.cur["terakhir"] = _jam(wall)
        self.cur["durasi_s"] = str(int(uptime_s))

    def _f(self, k):
        try:
            return float(self.cur[k])
        except (KeyError, ValueError, TypeError):
            return None

    def feed(self, v: float | None, motor_bergerak: bool, uptime_s: float, wall: float):
        """Dipanggil tiap 1 s dengan rata-rata tegangan (V) atau None."""
        if v is not None:
            if self._f("v_awal") is None:
                if motor_bergerak:
                    self._buf, self._buf_t0 = [], None
                else:
                    if self._buf_t0 is None:
                        self._buf_t0 = uptime_s
                    self._buf.append(v)
                    if uptime_s - self._buf_t0 >= AWAL_S:
                        self.cur["v_awal"] = f"{sum(self._buf) / len(self._buf):.2f}"
                        self.cur["awal_uptime_s"] = str(int(self._buf_t0))
                        self._t_simpan = None          # simpan segera
            self.cur["v_akhir"] = f"{v:.2f}"
            mn = self._f("v_min")
            if mn is None or v < mn:
                self.cur["v_min"] = f"{v:.2f}"
        self._isi_waktu(uptime_s, wall)
        if self._t_simpan is None or uptime_s - self._t_simpan >= SIMPAN_S:
            self._t_simpan = uptime_s
            self.simpan()

    def tutup(self, status: str, uptime_s: float, wall: float):
        self.cur["status"] = status
        self._isi_waktu(uptime_s, wall)
        self.simpan()

    def simpan(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            with tmp.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=KOLOM, extrasaction="ignore")
                w.writeheader()
                w.writerows(self.rows[-MAKS_BARIS:])
            tmp.replace(self.path)
        except OSError:
            pass

    # -------------------------------------------------------------- tampilan
    def snapshot(self, v_sekarang: float | None) -> dict:
        awal = self._f("v_awal")
        turun = None if awal is None or v_sekarang is None else round(awal - v_sekarang, 2)
        riwayat = []
        for r in reversed(self.rows[-6:-1]):
            riwayat.append({k: r.get(k, "") for k in ("mulai", "v_awal", "v_akhir", "v_min", "durasi_s", "status")})
        return {"awal_v": awal, "mulai": self.cur["mulai"], "durasi_s": int(self.cur["durasi_s"] or 0),
                "turun_v": turun, "v_min": self._f("v_min"), "riwayat": riwayat}


def boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "tidak-diketahui"


def uptime_s() -> float:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return time.monotonic()
