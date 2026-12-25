"""Uji pengontrol gerak terukur dengan motor simulasi (dua motor beda kecepatan)."""
import pytest

from sabda_web.gerak import GERAK, GerakTerukur, Kalibrasi, Opsi, tanda_dari_uji


class MotorSim:
    """tick/s = gain * (|duty| - mati) untuk |duty| di atas zona mati; sedikit inersia."""

    def __init__(self, gain, tanda_motor=1, tanda_enc=1, mati=50):
        self.gain, self.tm, self.te, self.mati = gain, tanda_motor, tanda_enc, mati
        self.pos, self.v = 0.0, 0.0

    def jalan(self, duty_mentah, dt):
        d = self.tm * duty_mentah
        target = 0.0 if abs(d) <= self.mati else self.gain * (abs(d) - self.mati) * (1 if d > 0 else -1)
        self.v += (target - self.v) * min(1.0, dt / 0.05)
        self.pos += self.v * dt

    @property
    def tick(self):
        return int(round(self.te * self.pos))


def simulasikan(jenis, putaran, sinkron=True, gain=(3.0, 2.2), tanda=((1, 1), (-1, 1)), cpr=(1000, 980)):
    kal = Kalibrasi()
    sim = {"l": MotorSim(gain[0], *tanda[0]), "r": MotorSim(gain[1], *tanda[1])}
    kal.tanda_motor = {"l": tanda[0][0], "r": tanda[1][0]}
    kal.tanda_enc = {"l": tanda[0][1], "r": tanda[1][1]}
    kal.cpr = {"l": cpr[0], "r": cpr[1]}
    mentah = lambda: {r: sim[r].tick for r in "lr"}  # noqa: E731
    g = GerakTerukur(jenis, putaran, kal, mentah(), Opsi(), sinkron=sinkron)
    t, dt, selisih_maks = 0.0, 0.04, 0.0
    while t < 30:
        pwm, selesai = g.langkah(mentah(), g.t0 + t)
        if selesai:
            break
        for _ in range(4):
            for r in "lr":
                sim[r].jalan(pwm[r], dt / 4)
        t += dt
        pos = g.posisi(mentah())
        if len(g.aktif) == 2:
            selisih_maks = max(selisih_maks, abs(abs(pos["l"]) / cpr[0] - abs(pos["r"]) / cpr[1]))
    for _ in range(25):  # berhenti: biarkan inersia habis
        for r in "lr":
            sim[r].jalan(0, dt)
    return g.hasil(mentah()), selisih_maks, t


@pytest.mark.parametrize("jenis", list(GERAK))
def test_semua_gerak_sampai_target(jenis):
    h, _, t = simulasikan(jenis, 1.0)
    assert t < 30
    for r, d in h["roda"].items():
        assert abs(d["error_deg"]) < 15, (r, d)


def test_sinkron_mengurangi_selisih():
    _, tanpa, _ = simulasikan("maju", 2.0, sinkron=False)
    _, dengan, _ = simulasikan("maju", 2.0, sinkron=True)
    assert dengan < tanpa / 2


def test_cpr_wajib():
    with pytest.raises(ValueError):
        GerakTerukur("maju", 1, Kalibrasi(), {"l": 0, "r": 0})


@pytest.mark.parametrize("maju, delta, harapan", [
    (True, 120, (1, 1)), (True, -120, (1, -1)), (False, 120, (-1, -1)), (False, -120, (-1, 1)),
])
def test_tanda_dari_uji(maju, delta, harapan):
    assert tanda_dari_uji(maju, delta) == harapan


def test_simpan_muat(tmp_path):
    k = Kalibrasi()
    k.cpr["l"], k.tanda_motor["r"] = 1234, -1
    f = tmp_path / "k.json"
    k.simpan(f)
    k2 = Kalibrasi.muat(f)
    assert k2.cpr["l"] == 1234 and k2.tanda_motor["r"] == -1 and k2.cpr["r"] is None
