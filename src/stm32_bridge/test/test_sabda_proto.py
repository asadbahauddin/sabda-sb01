"""Uji protokol SABDA. Jalankan: python -m unittest tools/test_sabda_proto.py"""
import struct
import unittest

from stm32_bridge import sabda_proto as sp


class TestCrc(unittest.TestCase):
    def test_vektor_standar_ccitt_false(self):
        # Nilai acuan CRC-16/CCITT-FALSE untuk "123456789"
        self.assertEqual(sp.crc16(b"123456789"), 0x29B1)

    def test_kosong(self):
        self.assertEqual(sp.crc16(b""), 0xFFFF)


class TestEncode(unittest.TestCase):
    def test_heartbeat_golden(self):
        # Frame acuan, juga dipakai sebagai komentar di firmware
        frame = sp.encode(sp.HEARTBEAT, 0x07)
        self.assertEqual(frame[:5], bytes([0xAA, 0x55, 0x00, 0x01, 0x07]))
        self.assertEqual(struct.unpack("<H", frame[5:])[0], sp.crc16(bytes([0, 1, 7])))
        self.assertEqual(len(frame), 7)

    def test_payload_terlalu_panjang(self):
        with self.assertRaises(ValueError):
            sp.encode(0x10, 0, bytes(65))

    def test_motor_pwm_dibatasi(self):
        f = next(sp.Parser().feed(sp.motor_pwm(1, 5000, -5000, 99999)))
        self.assertEqual(struct.unpack("<hhH", f.payload), (1000, -1000, 5000))


class TestParser(unittest.TestCase):
    def test_roundtrip(self):
        data = sp.encode(sp.ENCODER, 3, struct.pack("<iiI", -12345, 678, 1000))
        frames = list(sp.Parser().feed(data))
        self.assertEqual(len(frames), 1)
        d = sp.decode(frames[0])
        self.assertEqual((d["left"], d["right"], d["t_ms"]), (-12345, 678, 1000))

    def test_sampah_di_depan_dan_byte_per_byte(self):
        data = b"\x00\xAA\x13" + sp.encode(sp.ACK, 9, bytes([0x11, 9, 0]))
        p = sp.Parser()
        frames = []
        for b in data:
            frames += list(p.feed(bytes([b])))
        self.assertEqual(len(frames), 1)
        self.assertEqual(sp.decode(frames[0])["result"], "OK")

    def test_crc_salah_ditolak_lalu_pulih(self):
        bad = bytearray(sp.encode(sp.HEARTBEAT, 1))
        bad[-1] ^= 0xFF
        good = sp.encode(sp.HEARTBEAT, 2)
        p = sp.Parser()
        frames = list(p.feed(bytes(bad) + good))
        self.assertEqual([f.seq for f in frames], [2])
        self.assertEqual(p.crc_errors, 1)

    def test_panjang_mustahil(self):
        p = sp.Parser()
        frames = list(p.feed(bytes([0xAA, 0x55, 200]) + sp.encode(sp.HEARTBEAT, 5)))
        self.assertEqual([f.seq for f in frames], [5])

    def test_status_flags(self):
        f = sp.Frame(sp.STATUS, 0, struct.pack("<BHHI", 0b011, 2, 10, 5000))
        self.assertEqual(sp.decode(f)["flags"], ["FAILSAFE", "ESTOP"])


    def test_ultrasonic_valid_mask(self):
        p = struct.pack("<5HB", 1234, 0, 500, 0, 4000, 0b10101)
        d = sp.decode(sp.Frame(sp.ULTRASONIC, 0, p))
        self.assertEqual(d["m"], [1.234, None, 0.5, None, 4.0])

    def test_imu_skala(self):
        p = struct.pack("<16hbB", 981, 0, -981, 16, -32, 0, 400, 0, -160, 1440, -16, 8,
                        16384, 0, 0, -16384, 31, 0b11100100)
        d = sp.decode(sp.Frame(sp.IMU, 0, p))
        self.assertAlmostEqual(d["acc_ms2"][0], 9.81)
        self.assertEqual(d["gyr_dps"][:2], [1.0, -2.0])
        self.assertEqual(d["mag_uT"][0], 25.0)
        self.assertEqual(d["euler_deg"], {"heading": 90.0, "roll": -1.0, "pitch": 0.5})
        self.assertEqual(d["quat_wxyz"], [1.0, 0.0, 0.0, -1.0])
        self.assertEqual(d["temp_c"], 31)
        self.assertEqual(d["calib"], {"sys": 3, "gyr": 2, "acc": 1, "mag": 0})

    def test_battery(self):
        d = sp.decode(sp.Frame(sp.BATTERY, 0, struct.pack("<HH", 2100, 3301)))
        self.assertEqual(d, {"type": "BATTERY", "pin_mv": 2100, "vdda_mv": 3301})

    def test_battery_panjang_salah(self):
        self.assertEqual(sp.decode(sp.Frame(sp.BATTERY, 0, b"\x01\x02"))["type"], "0x85")

if __name__ == "__main__":
    unittest.main()
