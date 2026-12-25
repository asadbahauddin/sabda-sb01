"""Deteksi kata panggil "SABDA" pada transkrip Whisper.

Whisper bisa menulis nama robot dengan ejaan lain (sabdah, sapda, sabta, ...), jadi kata
dicocokkan secara toleran. Kata panggil hanya dicari di beberapa kata pertama supaya
kalimat yang kebetulan memuat kata mirip di tengah tidak dianggap memanggil robot.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

KATA = "sabda"
AMBANG = 0.75
MAKS_POSISI = 3  # kata panggil harus muncul di 3 kata pertama


def _mirip(w: str) -> bool:
    return w == KATA or SequenceMatcher(None, w, KATA).ratio() >= AMBANG


def pisahkan(transkrip: str) -> tuple[bool, str]:
    """Kembalikan (dipanggil, perintah_tanpa_kata_panggil)."""
    token = re.findall(r"[A-Za-z']+", transkrip)
    for i, w in enumerate(token[:MAKS_POSISI]):
        if _mirip(w.lower().replace("'", "")):
            return True, " ".join(token[i + 1:]).strip()
    return False, transkrip.strip()
