"""stm32_bridge: UART STM32 (/dev/ttyAMA0, 230400) <-> topic ROS2.

Publish:
  /imu/data            sensor_msgs/Imu            orientasi (NDOF) + gyro + accel
  /imu/mag             sensor_msgs/MagneticField
  /imu/euler           geometry_msgs/Vector3Stamped   x=roll, y=pitch, z=heading (derajat, nilai BNO055)
  /imu/temp            sensor_msgs/Temperature
  /ultrasonic/<nama>   sensor_msgs/Range          5 sensor, nama dari parameter ultrasonic_names
  /encoder/ticks       std_msgs/Int32MultiArray   [kiri, kanan]
  /stm32/status        diagnostic_msgs/DiagnosticStatus (flag, CRC error, kalibrasi BNO055, umur data)
  /battery             sensor_msgs/BatteryState   tegangan aki = pin_PA4 x batt_ratio + batt_offset_v (5 Hz)

Subscribe:
  /estop               std_msgs/Bool (transient local)  True -> ESTOP, False -> ESTOP_RESET
  /motor/pwm           std_msgs/Int32MultiArray   [kiri, kanan] per mil (-1000..1000), uji motor
  /encoder/reset       std_msgs/Empty             nolkan hitungan encoder di STM32

Kirim HEARTBEAT ke STM32 tiap 50 ms. Tiap /motor/pwm diteruskan sebagai MOTOR_PWM dengan
durasi motor_cmd_ms (default 300 ms): kalau perintah berhenti datang, STM32 menghentikan motor
sendiri (deadman). Duty dibatasi parameter max_duty_pm.
"""
import math
import threading
import time

import rclpy
import serial
from diagnostic_msgs.msg import DiagnosticStatus, KeyValue
from geometry_msgs.msg import Vector3Stamped
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, Imu, MagneticField, Range, Temperature
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, Empty, Int32MultiArray

from stm32_bridge import sabda_proto as sp

DEG2RAD = math.pi / 180.0


class Stm32Bridge(Node):
    def __init__(self):
        super().__init__('stm32_bridge')
        self.port = self.declare_parameter('port', '/dev/ttyAMA0').value
        self.baud = self.declare_parameter('baudrate', 230400).value
        self.names = list(self.declare_parameter(
            'ultrasonic_names',
            ['front', 'front_right', 'front_left', 'right', 'left']).value)
        self.imu_frame = self.declare_parameter('imu_frame', 'imu_link').value
        self.max_duty = int(self.declare_parameter('max_duty_pm', 300).value)
        self.cmd_ms = int(self.declare_parameter('motor_cmd_ms', 300).value)
        # Pembagi PA4 (PCB D10) nominal 1/11; terukur 1/12,1 (aki 25,4 V -> PA4 2,10 V, 2026-12-26).
        # Kalibrasi ulang setelah kabel dirapikan: ratio = V_aki_multimeter / V_pin.
        self.batt_ratio = float(self.declare_parameter('batt_ratio', 12.1).value)
        self.batt_offset = float(self.declare_parameter('batt_offset_v', 0.0).value)
        self.batt_empty_v = float(self.declare_parameter('batt_empty_v', 23.0).value)   # LVD cut-off
        self.batt_full_v = float(self.declare_parameter('batt_full_v', 25.4).value)     # istirahat penuh

        q = qos_profile_sensor_data
        self.pub_imu = self.create_publisher(Imu, 'imu/data', q)
        self.pub_mag = self.create_publisher(MagneticField, 'imu/mag', q)
        self.pub_eul = self.create_publisher(Vector3Stamped, 'imu/euler', q)
        self.pub_temp = self.create_publisher(Temperature, 'imu/temp', q)
        self.pub_us = [self.create_publisher(Range, f'ultrasonic/{n}', q) for n in self.names]
        self.pub_enc = self.create_publisher(Int32MultiArray, 'encoder/ticks', 10)
        self.pub_status = self.create_publisher(DiagnosticStatus, 'stm32/status', 10)
        self.pub_batt = self.create_publisher(BatteryState, 'battery', 10)

        self.ser = None
        self.seq = 0
        self.lock = threading.Lock()
        self.last_rx = 0.0
        self.last_imu = 0.0
        self.calib = None
        self.stats = {'frames': 0, 'unknown': 0}

        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(Bool, 'estop', self.on_estop, latched)
        self.create_subscription(Int32MultiArray, 'motor/pwm', self.on_motor_pwm, 10)
        self.create_subscription(Empty, 'encoder/reset', self.on_enc_reset, 10)

        self.create_timer(0.05, self.send_heartbeat)
        self.create_timer(1.0, self.watchdog)
        self.reader = threading.Thread(target=self.read_loop, daemon=True)
        self.reader.start()

    # ------------------------------------------------------------------ serial
    def open_serial(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.05)
            self.get_logger().info(f'UART terbuka: {self.port} @ {self.baud}')
        except serial.SerialException as e:
            self.ser = None
            self.get_logger().warn(f'Gagal membuka {self.port}: {e}', throttle_duration_sec=10.0)

    def write(self, data: bytes):
        with self.lock:
            if self.ser is None:
                return
            try:
                self.ser.write(data)
            except serial.SerialException as e:
                self.get_logger().warn(f'Tulis UART gagal: {e}')
                self.ser = None

    def send_heartbeat(self):
        self.send(sp.HEARTBEAT)

    def send(self, msg_id: int, payload: bytes = b''):
        self.seq = (self.seq + 1) & 0xFF
        self.write(sp.encode(msg_id, self.seq, payload))

    def on_estop(self, msg: Bool):
        # Dikirim 3x: satu frame bisa rusak di jalan (CRC); keduanya idempoten di firmware
        msg_id = sp.ESTOP if msg.data else sp.ESTOP_RESET
        for _ in range(3):
            self.send(msg_id)
        self.get_logger().warn('E-STOP dikirim ke STM32' if msg.data else 'E-STOP di-reset')

    def on_motor_pwm(self, msg: Int32MultiArray):
        if len(msg.data) != 2:
            self.get_logger().warn('motor/pwm harus [kiri, kanan]', throttle_duration_sec=5.0)
            return
        lim = max(0, min(1000, self.max_duty))
        l, r = (max(-lim, min(lim, int(v))) for v in msg.data)
        self.seq = (self.seq + 1) & 0xFF
        self.write(sp.motor_pwm(self.seq, l, r, self.cmd_ms))

    def on_enc_reset(self, _msg: Empty):
        self.send(sp.ENC_RESET)

    def read_loop(self):
        parser = sp.Parser()
        while rclpy.ok():
            if self.ser is None:
                self.open_serial()
                if self.ser is None:
                    time.sleep(1.0)
                    continue
            try:
                data = self.ser.read(512)
            except (serial.SerialException, TypeError, AttributeError):
                self.ser = None
                continue
            for frame in parser.feed(data):
                self.last_rx = time.monotonic()
                self.stats['frames'] += 1
                try:
                    self.on_frame(sp.decode(frame))
                except Exception as e:          # satu frame aneh tidak boleh mematikan thread
                    if not rclpy.ok():
                        return
                    self.get_logger().error(f'Gagal memproses frame: {e!r}',
                                            throttle_duration_sec=5.0)

    # ------------------------------------------------------------- publishing
    def on_frame(self, d: dict):
        t = d.get('type')
        now = self.get_clock().now().to_msg()
        if t == 'IMU':
            self.publish_imu(d, now)
        elif t == 'ULTRASONIC':
            for pub, name, m in zip(self.pub_us, self.names, d['m']):
                r = Range()
                r.header.stamp = now
                r.header.frame_id = f'us_{name}'
                r.radiation_type = Range.ULTRASOUND
                r.field_of_view = 15.0 * DEG2RAD
                r.min_range, r.max_range = 0.02, 4.0
                r.range = m if m is not None else math.inf    # REP-117: tak ada gema = +inf
                pub.publish(r)
        elif t == 'ENCODER':
            self.pub_enc.publish(Int32MultiArray(data=[d['left'], d['right']]))
        elif t == 'STATUS':
            self.publish_status(d)
        elif t == 'BATTERY':
            self.publish_battery(d, now)
        elif t == 'ACK':
            if d['result'] != 'OK':
                self.get_logger().warn(f"STM32 ACK 0x{d['for']:02X}: {d['result']}", throttle_duration_sec=2.0)
        else:
            self.stats['unknown'] += 1

    def publish_imu(self, d, now):
        self.last_imu = time.monotonic()
        self.calib = d['calib']
        w, x, y, z = d['quat_wxyz']
        m = Imu()
        m.header.stamp = now
        m.header.frame_id = self.imu_frame
        m.orientation.w, m.orientation.x, m.orientation.y, m.orientation.z = w, x, y, z
        g = d['gyr_dps']
        m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z = (v * DEG2RAD for v in g)
        a = d['acc_ms2']
        m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z = a
        self.pub_imu.publish(m)

        mg = MagneticField()
        mg.header = m.header
        mg.magnetic_field.x, mg.magnetic_field.y, mg.magnetic_field.z = (v * 1e-6 for v in d['mag_uT'])
        self.pub_mag.publish(mg)

        e = Vector3Stamped()
        e.header = m.header
        e.vector.x = d['euler_deg']['roll']
        e.vector.y = d['euler_deg']['pitch']
        e.vector.z = d['euler_deg']['heading']
        self.pub_eul.publish(e)

        tp = Temperature()
        tp.header = m.header
        tp.temperature = float(d['temp_c'])
        self.pub_temp.publish(tp)

    def publish_battery(self, d, now):
        v = d['pin_mv'] / 1000.0 * self.batt_ratio + self.batt_offset
        b = BatteryState()
        b.header.stamp = now
        b.header.frame_id = 'base_link'
        b.voltage = v
        b.temperature = b.current = b.charge = b.capacity = math.nan
        b.design_capacity = 12.0                       # 2x VRLA 12 Ah seri
        span = self.batt_full_v - self.batt_empty_v
        b.percentage = max(0.0, min(1.0, (v - self.batt_empty_v) / span)) if span > 0 else math.nan
        b.power_supply_status = BatteryState.POWER_SUPPLY_STATUS_DISCHARGING
        b.power_supply_technology = BatteryState.POWER_SUPPLY_TECHNOLOGY_UNKNOWN   # lead-acid tak ada konstanta
        b.present = d['pin_mv'] > 100
        b.location = f"PA4 {d['pin_mv']} mV, VDDA {d['vdda_mv']} mV, ratio {self.batt_ratio:g}"
        self.pub_batt.publish(b)

    def publish_status(self, d):
        s = DiagnosticStatus()
        s.name = 'stm32'
        s.hardware_id = 'nucleo-f446re'
        flags = d['flags']
        if 'ESTOP' in flags:
            s.level, s.message = DiagnosticStatus.ERROR, 'E-STOP aktif'
        elif 'FAILSAFE' in flags:
            s.level, s.message = DiagnosticStatus.WARN, 'Failsafe (tidak ada perintah)'
        else:
            s.level, s.message = DiagnosticStatus.OK, 'OK'
        kv = {
            'flags': ','.join(flags) or '-',
            'imu_ok': str('IMU_OK' in flags).lower(),
            'crc_errors': str(d['crc_errors']),
            'rx_frames': str(d['rx_frames']),
            'uptime_ms': str(d['uptime_ms']),
            'imu_age_s': f'{time.monotonic() - self.last_imu:.1f}' if self.last_imu else 'inf',
        }
        if self.calib:
            kv.update({f'calib_{k}': str(v) for k, v in self.calib.items()})
        s.values = [KeyValue(key=k, value=v) for k, v in kv.items()]
        self.pub_status.publish(s)

    def watchdog(self):
        if self.last_rx and time.monotonic() - self.last_rx > 1.0:
            self.get_logger().warn('Tidak ada data dari STM32 > 1 s', throttle_duration_sec=5.0)


def main():
    rclpy.init()
    node = Stm32Bridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        # Hentikan thread pembaca dulu (ia ikut publish), baru hancurkan node:
        # destroy_node menunggu publisher bebas, dan bisa terpotong SIGINT kedua.
        if rclpy.ok():
            rclpy.shutdown()
        node.reader.join(timeout=2.0)
        if node.ser is not None:
            node.ser.close()
        node.destroy_node()


if __name__ == '__main__':
    main()
