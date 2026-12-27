from sabda_web.jaringan import label_sinyal, parse_iw_link

IW = """Connected to 6c:c4:9f:f8:c2:50 (on wlan0)
	SSID: UTM-LabEksak
	freq: 5785.0
	RX: 34404417 bytes (48025 packets)
	signal: -55 dBm
	rx bitrate: 260.0 MBit/s
	tx bitrate: 292.5 MBit/s
"""


def test_parse_iw_link_tersambung():
    d = parse_iw_link(IW)
    assert d == {"tersambung": True, "ssid": "UTM-LabEksak", "dbm": -55, "tx_mbit": 292.5,
                 "rx_mbit": 260.0, "ghz": 5}


def test_parse_iw_link_putus():
    assert parse_iw_link("Not connected.") == {"tersambung": False}


def test_label_sinyal_batas():
    assert label_sinyal(-60) == ("sangat baik", 4)
    assert label_sinyal(-61) == ("baik", 3)
    assert label_sinyal(-67) == ("baik", 3)
    assert label_sinyal(-75) == ("cukup", 2)
    assert label_sinyal(-80) == ("buruk", 1)
    assert label_sinyal(-81) == ("sangat buruk", 0)
    assert label_sinyal(None) == ("tidak tersambung", 0)
