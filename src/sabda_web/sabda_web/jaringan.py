"""Konektivitas: sinyal WiFi yang sedang dipakai, ping ke router, Ethernet, dan pengaturan WiFi.

Pembacaan rutin ringan (tiap BACA_S detik): `iw dev wlan0 link` + satu ping ke router, tanpa root.
Pindai jaringan sekitar, simpan, hapus, dan pindah WiFi hanya lewat tombol, memakai pembantu root
/usr/local/sbin/sabda-wifi (sudo -n, satu-satunya perintah yang diizinkan sudoers).
Password WiFi hanya diteruskan ke pembantu lewat stdin: tidak disimpan, tidak dicatat di log.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from collections import deque
from pathlib import Path

HELPER = "/usr/local/sbin/sabda-wifi"
STATUS = Path("/run/sabda-wifi/hasil.json")
BACA_S = 5.0
PING_N = 12                      # 1 menit terakhir


def label_sinyal(dbm: int | None) -> tuple[str, int]:
    """(label, jumlah bar 0..4)."""
    if dbm is None:
        return "tidak tersambung", 0
    if dbm >= -60:
        return "sangat baik", 4
    if dbm >= -67:
        return "baik", 3
    if dbm >= -75:
        return "cukup", 2
    if dbm >= -80:
        return "buruk", 1
    return "sangat buruk", 0


def parse_iw_link(teks: str) -> dict:
    if "Connected to" not in teks:
        return {"tersambung": False}
    d = {"tersambung": True}
    for pola, kunci, ubah in ((r"SSID: (.*)", "ssid", str), (r"freq: ([\d.]+)", "freq", float),
                              (r"signal: (-?\d+) dBm", "dbm", int),
                              (r"tx bitrate: ([\d.]+) MBit/s", "tx_mbit", float),
                              (r"rx bitrate: ([\d.]+) MBit/s", "rx_mbit", float)):
        m = re.search(pola, teks)
        if m:
            d[kunci] = ubah(m.group(1).strip())
    if "freq" in d:
        d["ghz"] = 5 if d.pop("freq") > 4000 else 2.4
    return d


def _run(args, timeout=5, **kw):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def _baca(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


class Jaringan:
    def __init__(self, iface="wlan0", eth="eth0"):
        self.iface, self.eth = iface, eth
        self.data: dict = {}
        self.ping = deque(maxlen=PING_N)       # ms atau None (hilang)
        self.scan_hasil = None
        self.scan_t = None
        self.tersimpan = None
        self.helper_ok = Path(HELPER).exists()

    # --------------------------------------------------------- pembacaan rutin
    def baca(self):
        r = _run(["iw", "dev", self.iface, "link"])
        wifi = parse_iw_link(r.stdout) if r and r.returncode == 0 else {"tersambung": False}
        wifi["label"], wifi["bar"] = label_sinyal(wifi.get("dbm"))
        ip = {}
        r = _run(["ip", "-j", "-4", "addr"])
        try:
            for it in json.loads(r.stdout if r else "[]"):
                ip[it["ifname"]] = [a["local"] + "/" + str(a["prefixlen"]) for a in it.get("addr_info", [])]
        except (ValueError, KeyError, TypeError):
            pass
        gw = None
        r = _run(["ip", "-j", "route", "show", "default"])
        try:
            rute = json.loads(r.stdout if r else "[]")
            gw = next((x for x in rute if x.get("dev") == self.iface), rute[0] if rute else {}).get("gateway")
        except (ValueError, KeyError, TypeError, IndexError):
            pass
        if gw:
            r = _run(["ping", "-n", "-c1", "-W1", gw], timeout=3)
            m = re.search(r"time=([\d.]+) ms", r.stdout) if r else None
            self.ping.append(float(m.group(1)) if m else None)
        n = len(self.ping)
        ok = [x for x in self.ping if x is not None]
        self.data = {
            "wifi": {**wifi, "ip": ip.get(self.iface, [])},
            "ping": {"gateway": gw, "ms": self.ping[-1] if n else None,
                     "median_ms": sorted(ok)[len(ok) // 2] if ok else None,
                     "hilang_pct": round(100 * (n - len(ok)) / n) if n else None},
            "eth": {"kabel": _baca(f"/sys/class/net/{self.eth}/carrier") == "1", "ip": ip.get(self.eth, [])},
            "tailscale": ip.get("tailscale0", []),
            "t": time.time(),
        }

    # ------------------------------------------------------------- pembantu
    def _helper(self, *args, stdin: str | None = None, timeout=30):
        if not Path(HELPER).exists():
            return {"ok": False, "pesan": "Pembantu WiFi belum terpasang (/usr/local/sbin/sabda-wifi)"}
        r = _run(["sudo", "-n", HELPER, *args], timeout=timeout, input=stdin)
        if r is None:
            return {"ok": False, "pesan": "Pembantu WiFi tidak merespons"}
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "pesan": (r.stderr.strip() or "Gagal menjalankan pembantu WiFi")[:200]}

    def scan(self):
        h = self._helper("scan")
        if h.get("ok"):
            self.scan_hasil, self.scan_t = h["jaringan"], time.time()
        return h

    def muat_tersimpan(self):
        h = self._helper("list")
        if h.get("ok"):
            self.tersimpan = h["tersimpan"]
        return h

    def tambah(self, ssid: str, password: str):
        h = self._helper("add", ssid, stdin=password + "\n", timeout=40)
        self.muat_tersimpan()
        return h

    def hapus(self, ssid: str):
        h = self._helper("delete", ssid, timeout=40)
        self.muat_tersimpan()
        return h

    def sambung(self, ssid: str, perlu_internet: bool = True):
        args = ["connect", ssid] + ([] if perlu_internet else ["--tanpa-internet"])
        return self._helper(*args, timeout=15)

    def snapshot(self) -> dict:
        aksi = None
        try:
            aksi = json.loads(STATUS.read_text())
        except (OSError, ValueError):
            pass
        return {**self.data, "scan": self.scan_hasil, "scan_t": self.scan_t,
                "tersimpan": self.tersimpan, "aksi": aksi, "helper": Path(HELPER).exists()}
