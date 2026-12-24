"""Jalankan perintah apa pun sambil memantau tegangan 5 V Raspberry Pi 5.

Pemakaian:  python3 jaga_tegangan.py <perintah> [argumen...]
Kalau EXT5V_V < 4,75 V atau alarm under-voltage menyala, perintah dihentikan
(dan model Ollama diturunkan) supaya Pi tidak mati mendadak.
"""
import glob
import re
import subprocess
import sys
import time

BATAS_V = 4.75


def cari_alarm():
    for f in glob.glob("/sys/class/hwmon/hwmon*/name"):
        if open(f).read().strip() == "rpi_volt":
            return f.replace("name", "in0_lcrit_alarm")
    return None


def v5():
    out = subprocess.run(["vcgencmd", "pmic_read_adc", "EXT5V_V"],
                         capture_output=True, text=True).stdout
    m = re.search(r"=([\d.]+)V", out)
    return float(m.group(1)) if m else None


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    alarm_f = cari_alarm()
    proc = subprocess.Popen(sys.argv[1:])
    vmin, t0, dihentikan = 9.0, time.time(), False
    while proc.poll() is None:
        v = v5()
        alarm = bool(alarm_f) and open(alarm_f).read().strip() == "1"
        if v:
            vmin = min(vmin, v)
        if alarm or (v and v < BATAS_V):
            proc.kill()
            subprocess.run(["ollama", "stop", "qwen2.5:1.5b"], capture_output=True)
            print(f"!! DIHENTIKAN: tegangan {v} V, alarm under-voltage={alarm}", flush=True)
            dihentikan = True
            break
        time.sleep(0.2)
    print(f"[jaga] tegangan 5 V terendah: {vmin:.3f} V, durasi {time.time() - t0:.0f} s", flush=True)
    sys.exit(1 if dihentikan else proc.returncode)


if __name__ == "__main__":
    main()
