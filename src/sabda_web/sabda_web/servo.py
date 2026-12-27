"""Servo pan-tilt MG996R lewat PCA9685 di I2C1 Pi (/dev/i2c-1, GPIO2/3, alamat 0x40).

CH0 = tilt (pitch), CH1 = pan (yaw). Arah (diamati): pan 0° = kiri, 180° = kanan; tilt 0° = atas,
180° = bawah (90° = lurus ke depan). Untuk TF kamera (REP-103: yaw + = kiri, pitch + = menunduk):
yaw_rad = -(pan - 90°), pitch_rad = +(tilt - 90°). 50 Hz, sudut 0..180 derajat dipetakan linear ke pulsa
pulse_min_us..pulse_max_us (default 500..2500 us, umum untuk MG996R; dikalibrasi lewat web).
Tanpa library tambahan: tulis register langsung lewat ioctl I2C_SLAVE.
"""
import fcntl
import os
import threading
import time

I2C_SLAVE = 0x0703
MODE1, MODE2, PRESCALE, LED0_ON_L = 0x00, 0x01, 0xFE, 0x06
MODE1_SLEEP, MODE1_AI, MODE1_RESTART = 0x10, 0x20, 0x80
MODE2_OUTDRV = 0x04
OSC_HZ = 25_000_000
PWM_HZ = 50
PERIOD_US = 1_000_000 / PWM_HZ

CHANNELS = {'pan': 1, 'tilt': 0}       # sesuai pemasangan fisik: CH0 = pitch, CH1 = yaw


class ServoPCA9685:
    def __init__(self, bus: int = 1, addr: int = 0x40, pulse_min_us: int = 500, pulse_max_us: int = 2500):
        self.dev = f'/dev/i2c-{bus}'
        self.addr = addr
        self.pulse_min_us = pulse_min_us
        self.pulse_max_us = pulse_max_us
        self._fd = None
        self._lock = threading.Lock()
        self.state = {name: {'deg': None, 'us': None} for name in CHANNELS}
        self.error = None

    # ----------------------------------------------------------------- I2C
    def _write(self, reg: int, *data: int):
        os.write(self._fd, bytes([reg, *data]))

    def _open(self):
        fd = os.open(self.dev, os.O_RDWR)
        try:
            fcntl.ioctl(fd, I2C_SLAVE, self.addr)
            self._fd = fd
            prescale = round(OSC_HZ / (4096 * PWM_HZ)) - 1          # 121 untuk 50 Hz
            self._write(MODE1, MODE1_SLEEP)                          # prescale hanya bisa diubah saat sleep
            self._write(PRESCALE, prescale)
            self._write(MODE2, MODE2_OUTDRV)
            self._write(MODE1, MODE1_AI)                             # bangun + auto-increment
            time.sleep(0.001)                                        # osilator stabil (>500 us)
            self._write(MODE1, MODE1_AI | MODE1_RESTART)
        except OSError:
            os.close(fd)
            self._fd = None
            raise

    def _ensure(self):
        if self._fd is None:
            self._open()

    def _set_ticks(self, ch: int, on: int, off: int):
        base = LED0_ON_L + 4 * ch
        self._write(base, on & 0xFF, on >> 8, off & 0xFF, off >> 8)

    # ----------------------------------------------------------------- API
    def deg_to_us(self, deg: float) -> int:
        deg = max(0.0, min(180.0, float(deg)))
        return round(self.pulse_min_us + (self.pulse_max_us - self.pulse_min_us) * deg / 180.0)

    def set_angle(self, name: str, deg: float) -> dict:
        ch = CHANNELS[name]
        us = self.deg_to_us(deg)
        ticks = round(us * 4096 / PERIOD_US)
        with self._lock:
            try:
                self._ensure()
                self._set_ticks(ch, 0, ticks)
                self.error = None
            except OSError as e:
                self._close()
                self.error = f'PCA9685 tidak menjawab ({e.strerror})'
                raise
        self.state[name] = {'deg': round(max(0.0, min(180.0, float(deg))), 1), 'us': us}
        return self.state[name]

    def release(self):
        """Matikan pulsa semua channel servo: servo lemas, tidak panas/berdengung."""
        with self._lock:
            try:
                self._ensure()
                for ch in CHANNELS.values():
                    self._set_ticks(ch, 0, 0x1000)                   # bit FULL_OFF
                self.error = None
            except OSError as e:
                self._close()
                self.error = f'PCA9685 tidak menjawab ({e.strerror})'
                raise
        for name in CHANNELS:
            self.state[name] = {'deg': None, 'us': None}

    def _close(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def snapshot(self) -> dict:
        return {'channels': self.state, 'error': self.error,
                'pulse_min_us': self.pulse_min_us, 'pulse_max_us': self.pulse_max_us}
