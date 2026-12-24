"""Kesehatan Raspberry Pi dibaca langsung dari sysfs/procfs (tanpa ROS)."""
import glob
import re
import subprocess
import time

THROTTLE_BITS = {
    0: 'under-voltage', 1: 'frekuensi dibatasi', 2: 'throttling', 3: 'batas suhu lunak',
    16: 'pernah under-voltage', 17: 'pernah dibatasi', 18: 'pernah throttling',
    19: 'pernah batas suhu lunak',
}


def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


class SysMon:
    def __init__(self):
        self._cpu_prev = None
        self._thr = {'raw': None, 'flags': []}
        self._thr_t = 0.0
        self._pwr = {'ext5v_v': None, 'rails_w': None, 'undervolt': None}
        self._pwr_t = 0.0

    def _cpu_pct(self):
        line = _read('/proc/stat', 'cpu 0 0 0 0').splitlines()[0].split()[1:]
        v = [int(x) for x in line]
        idle, total = v[3] + (v[4] if len(v) > 4 else 0), sum(v)
        prev, self._cpu_prev = self._cpu_prev, (idle, total)
        if not prev or total == prev[1]:
            return None
        return round(100.0 * (1 - (idle - prev[0]) / (total - prev[1])), 1)

    def _throttled(self):
        if time.monotonic() - self._thr_t < 2.0:
            return self._thr
        self._thr_t = time.monotonic()
        try:
            out = subprocess.run(['vcgencmd', 'get_throttled'], capture_output=True,
                                 text=True, timeout=1.0).stdout.strip()
            raw = int(out.split('=')[1], 16)
            self._thr = {'raw': f'0x{raw:x}',
                         'flags': [n for b, n in THROTTLE_BITS.items() if raw & (1 << b)]}
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            self._thr = {'raw': None, 'flags': []}
        return self._thr

    def _power(self):
        """Tegangan 5 V masuk & perkiraan daya dari PMIC Pi 5 (vcgencmd pmic_read_adc), tiap 2 s.

        rails_w = jumlah V x I jalur internal PMIC (CPU, RAM, I/O). Tidak termasuk daya yang diambil
        perangkat USB, jadi daya total dari adaptor lebih besar dari angka ini.
        """
        if time.monotonic() - self._pwr_t < 2.0:
            return self._pwr
        self._pwr_t = time.monotonic()
        volts, amps = {}, {}
        try:
            out = subprocess.run(['vcgencmd', 'pmic_read_adc'], capture_output=True,
                                 text=True, timeout=1.0).stdout
            for name, kind, val in re.findall(r'(\w+)_([AV]) \w+\(\d+\)=([\d.]+)', out):
                (amps if kind == 'A' else volts)[name] = float(val)
        except (OSError, subprocess.SubprocessError):
            pass
        rails = [volts[n] * amps[n] for n in amps if n in volts]
        alarm = _read('/sys/class/hwmon/hwmon3/in0_lcrit_alarm')
        for f in glob.glob('/sys/class/hwmon/hwmon*/name'):
            if _read(f) == 'rpi_volt':
                alarm = _read(f.replace('name', 'in0_lcrit_alarm'))
        self._pwr = {
            'ext5v_v': round(volts['EXT5V'], 3) if 'EXT5V' in volts else None,
            'rails_w': round(sum(rails), 2) if rails else None,
            'undervolt': None if alarm is None else alarm == '1',
        }
        return self._pwr

    def read(self) -> dict:
        temp = _read('/sys/class/thermal/thermal_zone0/temp')
        fans = glob.glob('/sys/devices/platform/cooling_fan/hwmon/*/fan1_input')
        fan = _read(fans[0]) if fans else None
        mem = {}
        for line in (_read('/proc/meminfo', '') or '').splitlines():
            k, _, v = line.partition(':')
            mem[k] = int(v.split()[0]) if v.split() else 0
        load = (_read('/proc/loadavg', '0 0 0') or '0 0 0').split()
        up = float((_read('/proc/uptime', '0') or '0').split()[0])
        total = mem.get('MemTotal', 0)
        avail = mem.get('MemAvailable', 0)
        return {
            'temp_c': round(int(temp) / 1000.0, 1) if temp else None,
            'fan_rpm': int(fan) if fan else None,
            'throttled': self._throttled(),
            'power': self._power(),
            'cpu_pct': self._cpu_pct(),
            'load1': float(load[0]),
            'mem_used_mb': round((total - avail) / 1024),
            'mem_total_mb': round(total / 1024),
            'uptime_s': int(up),
        }
