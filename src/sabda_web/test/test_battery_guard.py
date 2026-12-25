import unittest

from sabda_web.battery_guard import BatteryGuard


class TestBatteryGuard(unittest.TestCase):
    def test_status_warna(self):
        g = BatteryGuard()
        g.feed(0, 25.4)
        self.assertEqual(g.state, 'ok')
        g = BatteryGuard(); g.feed(0, 24.0)
        self.assertEqual(g.state, 'rendah')
        g = BatteryGuard(); g.feed(0, 23.2)
        self.assertEqual(g.state, 'kritis')

    def test_lonjakan_motor_tidak_memicu(self):
        g = BatteryGuard()
        for t in range(60):
            g.feed(t, 22.5 if t % 10 == 0 else 24.8)   # drop sesaat tiap 10 s
            self.assertFalse(g.should_shutdown(t))
        self.assertEqual(g.state, 'ok')

    def test_shutdown_setelah_hold(self):
        g = BatteryGuard(hold_s=30)
        hasil = []
        for t in range(0, 60):
            g.feed(t, 23.2)
            hasil.append(g.should_shutdown(t))
        self.assertEqual(hasil.count(True), 1)          # sekali saja
        self.assertTrue(hasil[30])
        self.assertFalse(any(hasil[:30]))

    def test_pulih_mereset_hitungan(self):
        g = BatteryGuard(hold_s=30)
        for t in range(20):
            g.feed(t, 23.2)
        for t in range(20, 40):
            g.feed(t, 25.0)                              # rata-rata naik lagi
        self.assertIsNone(g.crit_since)
        self.assertFalse(g.should_shutdown(40))

    def test_bacaan_rusak_bukan_aki_habis(self):
        g = BatteryGuard(hold_s=5)
        for t in range(20):
            g.feed(t, 0.3)                               # kabel PA4 lepas
            self.assertFalse(g.should_shutdown(t))
        self.assertEqual(g.state, 'tidak_valid')
        g.feed(21, None)
        self.assertEqual(g.state, 'tidak_ada_data')

    def test_auto_shutdown_mati(self):
        g = BatteryGuard(hold_s=1, auto_shutdown=False)
        for t in range(5):
            g.feed(t, 23.0)
        self.assertFalse(g.should_shutdown(5))

    def test_snapshot_min_dan_hitung_mundur(self):
        g = BatteryGuard(hold_s=30)
        g.feed(0, 25.0)
        for t in range(11, 21):
            g.feed(t, 23.3)
        s = g.snapshot(20)
        self.assertEqual(s['state'], 'kritis')
        self.assertAlmostEqual(s['min10_v'], 23.3)
        self.assertEqual(s['shutdown_in_s'], 21)


if __name__ == '__main__':
    unittest.main()
