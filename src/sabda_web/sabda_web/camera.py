"""Kamera USB (Logitech C270, UVC) -> MJPEG untuk web.

Kamera hanya dibuka selama ada penonton (hemat CPU dan daya); ditutup otomatis
IDLE_CLOSE_S detik setelah penonton terakhir pergi.
"""
import json
import threading
import time
from pathlib import Path

try:
    import cv2
except ImportError:          # python3-opencv belum terpasang: web tetap jalan tanpa kamera
    cv2 = None

IDLE_CLOSE_S = 3.0


class Camera:
    def __init__(self, device=0, width=640, height=480, fps=10, quality=70, config_path=None):
        self.device, self.width, self.height = device, width, height
        self.config_path = Path(config_path) if config_path else None
        # Orientasi gambar (kamera terpasang terbalik di pan-tilt): balik vertikal / horizontal
        self.flip_v, self.flip_h = True, False
        try:
            d = json.loads(self.config_path.read_text())
            self.flip_v, self.flip_h = bool(d.get('flip_v', True)), bool(d.get('flip_h', False))
        except (AttributeError, OSError, ValueError):
            pass
        self.fps, self.quality = fps, quality
        self._lock = threading.Lock()
        self._viewers = 0
        self._last_viewer = 0.0
        self._jpeg = None
        self._seq = 0
        self._thread = None
        self.error = None if cv2 else 'python3-opencv tidak terpasang'
        self.real_fps = None

    # ------------------------------------------------------------ penonton
    def open_viewer(self):
        with self._lock:
            self._viewers += 1
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()

    def close_viewer(self):
        with self._lock:
            self._viewers = max(0, self._viewers - 1)
            self._last_viewer = time.monotonic()

    def set_flip(self, v: bool, h: bool):
        self.flip_v, self.flip_h = bool(v), bool(h)
        if self.config_path:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.config_path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'flip_v': self.flip_v, 'flip_h': self.flip_h}))
            tmp.replace(self.config_path)

    def frame(self):
        """(seq, jpeg bytes) frame terbaru, atau (seq, None)."""
        with self._lock:
            return self._seq, self._jpeg

    def snapshot(self):
        with self._lock:
            return {'viewers': self._viewers, 'aktif': self._thread is not None and self._thread.is_alive(),
                    'fps': self.real_fps, 'error': self.error,
                    'res': f'{self.width}x{self.height}', 'flip_v': self.flip_v, 'flip_h': self.flip_h}

    # ---------------------------------------------------------- penangkap
    def _run(self):
        if cv2 is None:
            return
        cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        if not cap.isOpened():
            self.error = f'Kamera /dev/video{self.device} tidak bisa dibuka'
            return
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.error = None
        enc = [int(cv2.IMWRITE_JPEG_QUALITY), self.quality]
        period, t_last, n, t0 = 1.0 / self.fps, 0.0, 0, time.monotonic()
        try:
            while True:
                with self._lock:
                    idle = self._viewers == 0 and time.monotonic() - self._last_viewer > IDLE_CLOSE_S
                if idle:
                    break
                ok, img = cap.read()
                if not ok:
                    self.error = 'Gagal membaca frame (kamera dicabut?)'
                    time.sleep(0.5)
                    continue
                now = time.monotonic()
                if now - t_last < period:
                    continue
                t_last = now
                if self.flip_v and self.flip_h:
                    img = cv2.flip(img, -1)
                elif self.flip_v:
                    img = cv2.flip(img, 0)
                elif self.flip_h:
                    img = cv2.flip(img, 1)
                ok, buf = cv2.imencode('.jpg', img, enc)
                if ok:
                    with self._lock:
                        self._jpeg, self._seq = buf.tobytes(), self._seq + 1
                    n += 1
                    if now - t0 >= 2.0:
                        self.real_fps, n, t0 = round(n / (now - t0), 1), 0, now
                    self.error = None
        finally:
            cap.release()
            with self._lock:
                self._jpeg, self.real_fps = None, None
