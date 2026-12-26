"""Uji pin BTS7960 lewat SWD (STM32CubeProgrammer CLI), tanpa firmware/UART.

CPU STM32 dihentikan, lalu pin dipaksa sebagai GPIO output:
  BTS #1: PA8 = RPWM, PA11 = LPWM     BTS #2: PB14 = RPWM, PB15 = LPWM     EN (keduanya): PC8
Urutan per siklus (EN HIGH terus):  RPWM 5 s -> semua LOW 1 s -> LPWM 5 s -> semua LOW 1 s.
Selesai (atau gagal / Ctrl+C): semua LOW, EN LOW, STM32 di-reset sehingga firmware jalan lagi.

PERINGATAN: dengan motor tersambung, ini memutar motor duty 100 % (24 V). Lepas motor atau angkat roda.
Pemakaian:  python tools/uji_bts_swd.py [--siklus 3] [--tahan 5] [--jeda 1] | [--semua-high 60]
"""
import argparse
import os
import re
import subprocess
import time

CLI = r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe"
CONN = ["-c", "port=SWD", "mode=HOTPLUG", "-halt"]

RCC_AHB1ENR = 0x40023830
GPIO = {"A": 0x40020000, "B": 0x40020400, "C": 0x40020800}
MODER, IDR, ODR = 0x00, 0x10, 0x14  # ODR (bukan BSRR): CLI memverifikasi tulisan, BSRR selalu terbaca 0
PIN_OUT = {"A": (8, 11), "B": (14, 15), "C": (8,)}


def cli(*args):
    r = subprocess.run([CLI, *CONN, *args], capture_output=True, text=True)
    if "Error" in r.stdout or r.returncode != 0:
        raise RuntimeError(r.stdout[-600:])
    return r.stdout


def baca(addr):
    out = cli("-r32", hex(addr), "4")
    m = re.search(r"0x%08X\s*:\s*([0-9A-Fa-f]{8})" % addr, out)
    if not m:
        raise RuntimeError("gagal membaca " + hex(addr))
    return int(m.group(1), 16)


def tulis(*pasangan):
    args = []
    for addr, val in pasangan:
        args += ["-w32", hex(addr), "0x%08X" % val]
    cli(*args)


def atur(port, high=(), low=()):
    """Ubah bit ODR satu port (baca-ubah-tulis; aman karena CPU dihentikan)."""
    v = baca(GPIO[port] + ODR)
    for p in high:
        v |= 1 << p
    for p in low:
        v &= ~(1 << p)
    tulis((GPIO[port] + ODR, v))


def level():
    a, b, c = (baca(GPIO[k] + IDR) for k in "ABC")
    bit = lambda v, p: (v >> p) & 1  # noqa: E731
    return (f"PA8={bit(a, 8)} PA11={bit(a, 11)} | PB14={bit(b, 14)} PB15={bit(b, 15)} | PC8(EN)={bit(c, 8)}")


def pwm(rpwm, lpwm):
    atur("A", high=[p for p, on in ((8, rpwm), (11, lpwm)) if on], low=[p for p, on in ((8, rpwm), (11, lpwm)) if not on])
    atur("B", high=[p for p, on in ((14, rpwm), (15, lpwm)) if on], low=[p for p, on in ((14, rpwm), (15, lpwm)) if not on])


def langkah(nama, rpwm, lpwm, detik):
    pwm(rpwm, lpwm)
    print(f"{time.strftime('%H:%M:%S')}  {nama:<22} {level()}", flush=True)
    time.sleep(detik)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--siklus", type=int, default=3)
    ap.add_argument("--tahan", type=float, default=5.0)
    ap.add_argument("--jeda", type=float, default=1.0)
    ap.add_argument("--semua-high", type=float, default=0, metavar="DETIK",
                    help="tahan RPWM, LPWM & EN semua HIGH selama DETIK (untuk mengukur), tanpa siklus; -1 = tanpa batas")
    ap.add_argument("--berhenti-file", default=os.path.join(os.environ.get("TEMP", "."), "sabda_bts_stop"),
                    help="mode tanpa batas berhenti (bersih) begitu file ini dibuat")
    a = ap.parse_args()

    try:
        tulis((RCC_AHB1ENR, baca(RCC_AHB1ENR) | 0x7))  # clock GPIOA/B/C
        pwm(False, False)
        atur("C", low=(8,))
        for port, pins in PIN_OUT.items():  # jadikan output tanpa mengubah pin lain
            m = baca(GPIO[port] + MODER)
            for p in pins:
                m = (m & ~(3 << (2 * p))) | (1 << (2 * p))
            tulis((GPIO[port] + MODER, m))
        atur("C", high=(8,))  # EN HIGH
        print(f"Mulai: EN HIGH. {level()}", flush=True)
        if a.semua_high < 0:
            if os.path.exists(a.berhenti_file):
                os.remove(a.berhenti_file)
            pwm(True, True)
            print(f"{time.strftime('%H:%M:%S')}  SEMUA HIGH tanpa batas (berhenti: buat {a.berhenti_file})  {level()}", flush=True)
            n = 0
            while not os.path.exists(a.berhenti_file):
                time.sleep(1)
                n += 1
                if n % 30 == 0:
                    print(f"{time.strftime('%H:%M:%S')}  masih HIGH   {level()}", flush=True)
            os.remove(a.berhenti_file)
            print("File berhenti ditemukan.", flush=True)
            return
        if a.semua_high > 0:
            pwm(True, True)
            print(f"{time.strftime('%H:%M:%S')}  SEMUA HIGH {a.semua_high:.0f} s   {level()}", flush=True)
            t_akhir = time.time() + a.semua_high
            while time.time() < t_akhir:
                time.sleep(min(10, max(0, t_akhir - time.time())))
                print(f"{time.strftime('%H:%M:%S')}  sisa {max(0, t_akhir - time.time()):3.0f} s   {level()}", flush=True)
            return
        for s in range(1, a.siklus + 1):
            print(f"--- siklus {s}/{a.siklus}")
            langkah("RPWM HIGH (LPWM LOW)", True, False, a.tahan)
            langkah("semua LOW (jeda)", False, False, a.jeda)
            langkah("LPWM HIGH (RPWM LOW)", False, True, a.tahan)
            langkah("semua LOW (jeda)", False, False, a.jeda)
    finally:
        try:
            pwm(False, False)
            atur("C", low=(8,))
            print(f"Selesai: {level()}")
        finally:
            subprocess.run([CLI, "-c", "port=SWD", "mode=HOTPLUG", "-rst"], capture_output=True)
            print("STM32 di-reset, firmware berjalan lagi.")


if __name__ == "__main__":
    main()
