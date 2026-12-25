"""Penjaga aki 24 V (2x VRLA 12 V seri): status warna, minimum 10 menit, shutdown otomatis.

Tegangan aki turun sesaat saat motor menarik arus besar, jadi status memakai rata-rata
AVG_S detik, dan shutdown baru dipicu kalau rata-rata itu di bawah crit_v terus-menerus
selama hold_s detik. LVD hardware memutus di 23 V; Pi dimatikan rapi sebelum itu.
Nilai di bawah min_valid_v dianggap pembacaan rusak (kabel PA4 lepas), bukan aki habis.
"""
from collections import deque

AVG_S = 10.0
MIN_WINDOW_S = 600.0


class BatteryGuard:
    def __init__(self, warn_v=24.4, crit_v=23.5, hold_s=30.0, min_valid_v=15.0, auto_shutdown=True):
        self.warn_v, self.crit_v, self.hold_s = warn_v, crit_v, hold_s
        self.min_valid_v, self.auto_shutdown = min_valid_v, auto_shutdown
        self._avg = deque()          # (t, v) selama AVG_S
        self._hist = deque()         # (t, v_rata2) tiap feed, untuk minimum 10 menit
        self.crit_since = None
        self.triggered = False
        self.last_v = None

    def feed(self, t, v):
        """v = tegangan terbaru (V) atau None bila data basi/tidak ada."""
        self.last_v = v
        if v is None or v < self.min_valid_v:
            self._avg.clear()
            self.crit_since = None
            return
        self._avg.append((t, v))
        while self._avg and t - self._avg[0][0] > AVG_S:
            self._avg.popleft()
        a = self.avg
        self._hist.append((t, a))
        while self._hist and t - self._hist[0][0] > MIN_WINDOW_S:
            self._hist.popleft()
        if a < self.crit_v:
            if self.crit_since is None:
                self.crit_since = t
        else:
            self.crit_since = None

    @property
    def avg(self):
        return sum(v for _, v in self._avg) / len(self._avg) if self._avg else None

    @property
    def state(self):
        a = self.avg
        if self.last_v is None:
            return 'tidak_ada_data'
        if a is None:
            return 'tidak_valid'
        return 'kritis' if a < self.crit_v else 'rendah' if a < self.warn_v else 'ok'

    def should_shutdown(self, t):
        if not self.auto_shutdown or self.triggered or self.crit_since is None:
            return False
        if t - self.crit_since >= self.hold_s:
            self.triggered = True
            return True
        return False

    def snapshot(self, t):
        mn = min((v for _, v in self._hist), default=None)
        left = None
        if self.crit_since is not None and self.auto_shutdown and not self.triggered:
            left = max(0.0, self.hold_s - (t - self.crit_since))
        r = lambda x, n=2: None if x is None else round(x, n)
        return {'state': self.state, 'v': r(self.last_v), 'avg_v': r(self.avg), 'min10_v': r(mn),
                'warn_v': self.warn_v, 'crit_v': self.crit_v, 'auto_shutdown': self.auto_shutdown,
                'shutdown_in_s': r(left, 0), 'shutdown_triggered': self.triggered}
