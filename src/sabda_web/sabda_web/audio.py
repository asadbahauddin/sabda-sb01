"""Speaker SABDA: PCM5102 (I2S) -> XH-A232 -> speaker kecil.

Suara diputar lewat perangkat ALSA "default" (lihat /etc/asound.conf, salinan di repo
pi/etc/asound.conf): plug -> softvol "Master" -> PCM5102. PCM5102 tidak punya pengatur
volume dan XH-A232 tidak punya kenop, jadi kontrol "Master" adalah satu-satunya pengatur.

Batas volume (cap_pct) disimpan di ~/.config/sabda/audio.json. Web menolak volume di atas
batas, kecuali saat kalibrasi (naik 5% per langkah atas perintah pengguna).
Persen = nilai mentah amixer 0..255 (skala dB linear -51..0 dB), sama seperti `amixer sset 30%`.
"""
import json
import math
import re
import subprocess
import threading
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path

RATE = 48000
AMP = 0.5                       # -6 dBFS: sisakan ruang agar tidak clipping
FADE_S = 0.02                   # fade in/out supaya tidak "klik"
CAP_DEFAULT = 30                # batas awal permintaan user (sebelum kalibrasi)
STEP_PCT = 5
TEXT_MAX = 200
KAL_KALIMAT = 'Tes suara SABDA. Satu, dua, tiga.'
APLAY = ['aplay', '-q', '-D', 'default']
CHANNEL_NAMA = {'l': 'kiri', 'r': 'kanan', 'lr': 'kiri+kanan'}


def sine_pcm(freq: float, dur_s: float, ch: str = 'lr', rate: int = RATE, amp: float = AMP) -> bytes:
    """PCM S16_LE stereo berisi sinus di kanal 'l', 'r' atau 'lr' (kanal lain diam)."""
    if ch not in CHANNEL_NAMA:
        raise ValueError('Kanal harus l, r atau lr')
    n = int(rate * dur_s)
    fade = max(1, int(rate * FADE_S))
    out = array('h', bytes(4 * n))
    k = 2 * math.pi * freq / rate
    for i in range(n):
        g = min(1.0, i / fade, (n - 1 - i) / fade)
        v = int(32767 * amp * g * math.sin(k * i))
        if ch in ('l', 'lr'):
            out[2 * i] = v
        if ch in ('r', 'lr'):
            out[2 * i + 1] = v
    return out.tobytes()


def clamp_pct(v, hi: int = 100) -> int:
    return max(0, min(hi, int(round(float(v)))))


def pct_to_db(pct: int) -> float:
    """Perkiraan dB softvol (resolusi 256, -51..0 dB) untuk ditampilkan di web."""
    raw = round(pct * 255 / 100)
    return round(-51.0 + 51.0 * raw / 255, 1)


@dataclass
class AudioConfig:
    cap_pct: int = CAP_DEFAULT
    volume_pct: int = CAP_DEFAULT
    cap_dikalibrasi: bool = False

    @classmethod
    def muat(cls, path: Path) -> 'AudioConfig':
        try:
            d = json.loads(path.read_text())
            c = cls(**{k: d[k] for k in ('cap_pct', 'volume_pct', 'cap_dikalibrasi') if k in d})
        except (OSError, ValueError, TypeError):
            c = cls()
        c.cap_pct = clamp_pct(c.cap_pct)
        c.volume_pct = clamp_pct(c.volume_pct, c.cap_pct)
        return c

    def simpan(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(asdict(self), indent=2))
        tmp.replace(path)


class Speaker:
    def __init__(self, config_path: Path):
        self.path = config_path
        self.cfg = AudioConfig.muat(config_path)
        self._lock = threading.Lock()
        self._procs: list = []
        self.playing = None
        self.error = None
        self.kalibrasi = False          # True = boleh melewati batas (langkah kalibrasi)
        try:
            self._amixer(self.cfg.volume_pct)
        except (OSError, RuntimeError) as e:
            self.error = str(e)

    # -------------------------------------------------------------- volume
    def _amixer(self, pct: int):
        r = subprocess.run(['amixer', '-q', 'sset', 'Master', f'{pct}%'],
                           capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            # Kontrol softvol baru muncul setelah perangkat default pernah dipakai sekali
            subprocess.run(APLAY + ['-f', 'S16_LE', '-r', str(RATE), '-c', '2', '-d', '1', '/dev/zero'],
                           capture_output=True, timeout=5)
            r = subprocess.run(['amixer', '-q', 'sset', 'Master', f'{pct}%'],
                               capture_output=True, text=True, timeout=5)
            if r.returncode != 0:
                raise RuntimeError('amixer gagal: ' + (r.stderr.strip() or 'kontrol Master tidak ada'))

    def volume_terbaca(self):
        r = subprocess.run(['amixer', 'sget', 'Master'], capture_output=True, text=True, timeout=5)
        m = re.search(r'\[(\d+)%\]', r.stdout)
        return int(m.group(1)) if m else None

    def set_volume(self, pct, lewati_batas: bool = False) -> int:
        batas = 100 if lewati_batas else self.cfg.cap_pct
        pct = clamp_pct(pct, batas)
        self._amixer(pct)
        self.cfg.volume_pct = pct
        self.cfg.simpan(self.path)
        self.error = None
        return pct

    # -------------------------------------------------------------- putar
    def stop(self):
        with self._lock:
            for p in self._procs:
                if p.poll() is None:
                    p.kill()
            for p in self._procs:
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            self._procs = []
            self.playing = None

    def _sedang_main(self) -> bool:
        return any(p.poll() is None for p in self._procs)

    def play_sine(self, freq: float, ch: str, dur_s: float):
        if not 50 <= freq <= 8000:
            raise ValueError('Frekuensi 50..8000 Hz')
        if not 0.2 <= dur_s <= 10:
            raise ValueError('Durasi 0,2..10 s')
        pcm = sine_pcm(freq, dur_s, ch)
        self.stop()
        with self._lock:
            p = subprocess.Popen(APLAY + ['-t', 'raw', '-f', 'S16_LE', '-r', str(RATE), '-c', '2'],
                                 stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            self._procs = [p]
            self.playing = f'sinus {freq:g} Hz {CHANNEL_NAMA[ch]} {dur_s:g} s'

        def tulis():
            try:
                p.stdin.write(pcm)
                p.stdin.close()
            except (BrokenPipeError, ValueError, OSError):
                pass               # dihentikan pengguna
        threading.Thread(target=tulis, daemon=True).start()

    def say(self, text: str, label: str = None):
        text = ' '.join(str(text).split())[:TEXT_MAX]
        if not text:
            raise ValueError('Teks kosong')
        self.stop()
        with self._lock:
            # Tanpa shell: teks dikirim sebagai argumen, aman dari karakter khusus
            tts = subprocess.Popen(['espeak-ng', '-v', 'id', '-s', '150', '--stdout', '--', text],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            out = subprocess.Popen(APLAY, stdin=tts.stdout, stderr=subprocess.PIPE)
            tts.stdout.close()
            self._procs = [tts, out]
            self.playing = label or f'ucapkan: "{text[:40]}"'

    # ----------------------------------------------------------- kalibrasi
    def kal_langkah(self, arah: int):
        """Naik/turun 5% (boleh melewati batas) lalu putar kalimat uji."""
        self.kalibrasi = True
        pct = self.set_volume(self.cfg.volume_pct + arah * STEP_PCT, lewati_batas=True)
        self.say(KAL_KALIMAT, label=f'kalibrasi: kalimat uji di {pct}%')
        return pct

    def kal_uji(self):
        self.say(KAL_KALIMAT, label=f'kalibrasi: kalimat uji di {self.cfg.volume_pct}%')

    def kal_set_batas(self, pct: int):
        self.cfg.cap_pct = clamp_pct(pct)
        self.cfg.cap_dikalibrasi = True
        self.kalibrasi = False
        self.set_volume(min(self.cfg.volume_pct, self.cfg.cap_pct))
        return self.cfg.cap_pct

    def kal_reset(self):
        self.cfg.cap_pct = CAP_DEFAULT
        self.cfg.cap_dikalibrasi = False
        self.kalibrasi = False
        self.set_volume(min(self.cfg.volume_pct, CAP_DEFAULT))

    # ------------------------------------------------------------- status
    def snapshot(self) -> dict:
        if self.playing and not self._sedang_main():
            gagal = [p for p in self._procs if p.returncode not in (0, None, -9)]
            if gagal and gagal[-1].stderr is not None:
                try:
                    self.error = (gagal[-1].stderr.read() or b'').decode(errors='replace').strip()[:200] or None
                except (OSError, ValueError):
                    pass
            self.playing = None
        v = self.cfg.volume_pct
        return {'playing': self.playing, 'volume_pct': v, 'volume_db': pct_to_db(v),
                'cap_pct': self.cfg.cap_pct, 'cap_db': pct_to_db(self.cfg.cap_pct),
                'cap_dikalibrasi': self.cfg.cap_dikalibrasi, 'kalibrasi': self.kalibrasi,
                'error': self.error}
