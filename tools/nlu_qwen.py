"""Penghubung lama: modul NLU kini ada di paket ROS src/sabda_voice/sabda_voice/nlu.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "sabda_voice"))
from sabda_voice.nlu import *  # noqa: E402,F401,F403
from sabda_voice.nlu import _messages  # noqa: E402,F401
