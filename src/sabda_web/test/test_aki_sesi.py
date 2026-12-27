import csv

from sabda_web.aki_sesi import AWAL_S, SesiAki


def _baca(p):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def test_v_awal_dari_rata2_saat_diam(tmp_path):
    p = tmp_path / "aki.csv"
    s = SesiAki(p, "boot1", uptime_s=20, wall=1000)
    t = 20
    for i in range(int(AWAL_S) + 1):
        s.feed(25.0 + (0.2 if i % 2 else 0.0), False, t, 1000 + t)
        t += 1
    snap = s.snapshot(24.9)
    assert abs(snap["awal_v"] - 25.09) < 0.02
    assert snap["turun_v"] == round(snap["awal_v"] - 24.9, 2)


def test_motor_bergerak_menunda_v_awal(tmp_path):
    s = SesiAki(tmp_path / "aki.csv", "b", 5, 100)
    for t in range(5, 30):
        s.feed(24.0, True, t, 100 + t)
    assert s.snapshot(24.0)["awal_v"] is None


def test_restart_web_di_boot_sama_tidak_buat_sesi_baru(tmp_path):
    p = tmp_path / "aki.csv"
    s = SesiAki(p, "b", 5, 100)
    for t in range(5, 20):
        s.feed(25.3, False, t, 100 + t)
    s2 = SesiAki(p, "b", 60, 160)
    assert len(s2.rows) == 1 and s2.snapshot(25.0)["awal_v"] == 25.3


def test_sesi_lama_tanpa_shutdown_ditandai_putus(tmp_path):
    p = tmp_path / "aki.csv"
    SesiAki(p, "b1", 5, 100)
    a = SesiAki(p, "b2", 5, 500)
    rows = _baca(p)
    assert [r["status"] for r in rows] == ["putus", "berjalan"]
    a.tutup("shutdown", 50, 545)
    SesiAki(p, "b3", 5, 900)
    assert [r["status"] for r in _baca(p)] == ["putus", "shutdown", "berjalan"]


def test_v_min_dan_riwayat(tmp_path):
    p = tmp_path / "aki.csv"
    a = SesiAki(p, "b1", 5, 100)
    for t, v in [(5, 25.0), (6, 23.8), (7, 24.5)]:
        a.feed(v, True, t, 100 + t)
    a.simpan()          # di Pi disimpan tiap 60 s; daya putus mendadak kehilangan <= 1 menit terakhir
    b = SesiAki(p, "b2", 5, 900)
    r = b.snapshot(None)["riwayat"]
    assert len(r) == 1 and r[0]["v_min"] == "23.80" and r[0]["status"] == "putus"
