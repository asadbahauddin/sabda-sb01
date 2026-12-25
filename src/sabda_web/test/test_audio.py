"""Uji logika speaker yang tidak butuh hardware: PCM sinus, batas volume, simpan/muat."""
from array import array

import pytest

from sabda_web.audio import CAP_DEFAULT, RATE, AudioConfig, clamp_pct, pct_to_db, sine_pcm


def _stereo(pcm):
    a = array('h')
    a.frombytes(pcm)
    return a[0::2], a[1::2]


def test_panjang_dan_kanal_kiri():
    l, r = _stereo(sine_pcm(440, 0.5, 'l'))
    assert len(l) == len(r) == RATE // 2
    assert max(abs(x) for x in l) > 10000
    assert all(x == 0 for x in r)


def test_kanal_kanan_dan_dua():
    l, r = _stereo(sine_pcm(440, 0.2, 'r'))
    assert all(x == 0 for x in l) and max(r) > 10000
    l, r = _stereo(sine_pcm(440, 0.2, 'lr'))
    assert list(l) == list(r)


def test_tidak_clipping_dan_fade():
    l, _ = _stereo(sine_pcm(1000, 0.3, 'l'))
    assert max(abs(x) for x in l) <= 32767 * 0.5 + 1
    assert abs(l[0]) < 50 and abs(l[-1]) < 50        # fade in/out: tanpa klik


def test_kanal_salah():
    with pytest.raises(ValueError):
        sine_pcm(440, 0.1, 'x')


def test_clamp_dan_db():
    assert clamp_pct(150) == 100 and clamp_pct(-3) == 0 and clamp_pct(55, hi=30) == 30
    assert pct_to_db(100) == 0.0 and pct_to_db(0) == -51.0
    assert -36.5 < pct_to_db(30) < -35.0             # sama dengan amixer: 30% = -35,8 dB


def test_config_simpan_muat(tmp_path):
    p = tmp_path / 'audio.json'
    assert AudioConfig.muat(p).cap_pct == CAP_DEFAULT        # file belum ada -> default
    AudioConfig(cap_pct=45, volume_pct=80, cap_dikalibrasi=True).simpan(p)
    c = AudioConfig.muat(p)
    assert c.cap_pct == 45 and c.cap_dikalibrasi
    assert c.volume_pct == 45                                  # volume tersimpan dipotong ke batas
