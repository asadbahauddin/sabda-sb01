"""Kamera USB (Logitech C270, UVC) -> MJPEG untuk web.

Kamera hanya dibuka selama ada penonton (hemat CPU dan daya); ditutup otomatis
IDLE_CLOSE_S detik setelah penonton terakhir pergi.
"""
import threading
import time

try:
    import cv2
except ImportError:          # python3-opencv belum terpasang: web tetap jalan tanpa kamera
    cv2 = None

IDLE_CLOSE_S = 3.0


class Camera:
    def __init__(self, device=0, width=640, height=480, fps=10, quality=70):
        self.device, self.width, self.height = device, width, height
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

    def frame(self):
        """(seq, jpeg bytes) frame terbaru, atau (seq, None)."""
        with self._lock:
            return self._seq, self._jpeg

    def snapshot(self):
        with self._lock:
            return {'viewers': self._viewers, 'aktif': self._thread is not None and self._thread.is_alive(),
                    'fps': self.real_fps, 'error': self.error,
                    'res': f'{self.width}x{self.height}'}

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
