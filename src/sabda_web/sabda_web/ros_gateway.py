"""Node rclpy yang men-subscribe telemetri dan menyimpan nilai terakhir untuk web."""
import math
import threading
import time

from diagnostic_msgs.msg import DiagnosticStatus
from geometry_msgs.msg import Vector3Stamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, Imu, LaserScan, MagneticField, Range, Temperature
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, Empty, Int32MultiArray

LEVELS = {0: 'OK', 1: 'WARN', 2: 'ERROR', 3: 'STALE'}


def _f(v):
    """float aman untuk JSON (inf/nan -> None)."""
    return None if v is None or math.isinf(v) or math.isnan(v) else round(float(v), 4)


class RosGateway(Node):
    def __init__(self):
        super().__init__('sabda_web')
        self.us_names = list(self.declare_parameter(
            'ultrasonic_names',
            ['front', 'front_right', 'front_left', 'right', 'left']).value)
        self._lock = threading.Lock()
        self._d = {}
        q = qos_profile_sensor_data
        self.create_subscription(Imu, 'imu/data', self._imu, q)
        self.create_subscription(Vector3Stamped, 'imu/euler', self._euler, q)
        self.create_subscription(MagneticField, 'imu/mag', self._mag, q)
        self.create_subscription(Temperature, 'imu/temp', self._temp, q)
        for n in self.us_names:
            self.create_subscription(Range, f'ultrasonic/{n}', lambda m, n=n: self._us(n, m), q)
        self.create_subscription(Int32MultiArray, 'encoder/ticks', self._enc, 10)
        self.create_subscription(DiagnosticStatus, 'stm32/status', self._status, 10)
        self.create_subscription(BatteryState, 'battery', self._battery, 10)
        self.create_subscription(LaserScan, 'scan', self._scan, q)
        # Arah 0 deg LIDAR relatif ke depan robot (sama dengan yaw TF base_link->laser_frame)
        self.lidar_yaw = float(self.declare_parameter('lidar_yaw', 0.0).value)
        self._scan_t = []                       # waktu terima scan terakhir, untuk menghitung Hz
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self._pub_estop = self.create_publisher(Bool, 'estop', latched)
        self._pub_pwm = self.create_publisher(Int32MultiArray, 'motor/pwm', 10)
        self._pub_enc_reset = self.create_publisher(Empty, 'encoder/reset', 10)

    def estop(self, on: bool = True):
        """True: STM32 kunci motor (ESTOP). False: lepas kunci (ESTOP_RESET)."""
        self._pub_estop.publish(Bool(data=bool(on)))

    def motor_pwm(self, left_pm: int, right_pm: int):
        """Duty per mil; stm32_bridge meneruskan dengan durasi pendek (deadman)."""
        self._pub_pwm.publish(Int32MultiArray(data=[int(left_pm), int(right_pm)]))

    def encoder_reset(self):
        self._pub_enc_reset.publish(Empty())

    def encoder_raw(self):
        """(tick mentah {l, r}, umur detik) atau (None, None)."""
        with self._lock:
            v = self._d.get('encoder')
        if not v:
            return None, None
        t, (left, right) = v[0], v[1][:2]
        return {'l': left, 'r': right}, time.monotonic() - t

    def stm32_flags(self) -> str:
        with self._lock:
            v = self._d.get('stm32')
        return v[1]['values'].get('flags', '') if v else ''

    def _put(self, key, value):
        with self._lock:
            self._d[key] = (time.monotonic(), value)

    def _imu(self, m):
        o, g, a = m.orientation, m.angular_velocity, m.linear_acceleration
        self._put('imu', {'quat_wxyz': [_f(o.w), _f(o.x), _f(o.y), _f(o.z)],
                          'gyr_dps': [_f(math.degrees(v)) for v in (g.x, g.y, g.z)],
                          'acc_ms2': [_f(a.x), _f(a.y), _f(a.z)]})

    def _euler(self, m):
        self._put('euler', {'roll': _f(m.vector.x), 'pitch': _f(m.vector.y), 'heading': _f(m.vector.z)})

    def _mag(self, m):
        f = m.magnetic_field
        self._put('mag', [_f(v * 1e6) for v in (f.x, f.y, f.z)])

    def _temp(self, m):
        self._put('imu_temp', _f(m.temperature))

    def _us(self, name, m):
        self._put(f'us_{name}', _f(m.range))

    def _enc(self, m):
        self._put('encoder', list(m.data))

    def _scan(self, m):
        now = time.monotonic()
        self._scan_t = [t for t in self._scan_t if now - t < 3.0] + [now]
        hz = (len(self._scan_t) - 1) / (self._scan_t[-1] - self._scan_t[0]) if len(self._scan_t) > 2 else None
        # jarak dibulatkan ke cm agar ringan dikirim ke browser; tidak valid -> None
        r = [round(x, 2) if math.isfinite(x) and m.range_min <= x <= m.range_max else None for x in m.ranges]
        self._put('scan', {'angle_min': m.angle_min + self.lidar_yaw, 'angle_inc': m.angle_increment, 'r': r,
                           'range_max': m.range_max, 'hz': None if hz is None else round(hz, 1),
                           'frame': m.header.frame_id})

    def _battery(self, m):
        self._put('battery', {'v': _f(m.voltage), 'pct': _f(m.percentage), 'info': m.location})

    def battery(self):
        """(data, umur_s) pembacaan aki terakhir, atau (None, None)."""
        with self._lock:
            item = self._d.get('battery')
        return (None, None) if item is None else (item[1], time.monotonic() - item[0])

    def _status(self, m):
        self._put('stm32', {'level': LEVELS.get(int.from_bytes(m.level, 'little')
                                                if isinstance(m.level, bytes) else int(m.level), '?'),
                            'message': m.message,
                            'values': {kv.key: kv.value for kv in m.values}})

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            d = dict(self._d)

        def get(key):
            if key not in d:
                return None, None
            t, v = d[key]
            return v, round(now - t, 2)

        stm32, stm32_age = get('stm32')
        imu, imu_age = get('imu')
        euler, _ = get('euler')
        mag, _ = get('mag')
        temp, _ = get('imu_temp')
        enc, enc_age = get('encoder')
        scan, scan_age = get('scan')
        calib = None
        if stm32 and 'calib_sys' in stm32['values']:
            calib = {k: int(stm32['values'][f'calib_{k}']) for k in ('sys', 'gyr', 'acc', 'mag')}
        us = {}
        for n in self.us_names:
            v, age = get(f'us_{n}')
            us[n] = {'m': v, 'age_s': age}
        return {
            'stm32': {'online': stm32_age is not None and stm32_age < 1.0, 'age_s': stm32_age,
                      **(stm32 or {})},
            'imu': {'online': imu_age is not None and imu_age < 0.5, 'age_s': imu_age,
                    'euler_deg': euler, 'mag_uT': mag, 'temp_c': temp, 'calib': calib,
                    **(imu or {})},
            'ultrasonic': us,
            'encoder': {'left': enc[0], 'right': enc[1], 'age_s': enc_age} if enc else None,
            'lidar': {'online': scan_age is not None and scan_age < 1.0, 'age_s': scan_age, **(scan or {})},
        }
