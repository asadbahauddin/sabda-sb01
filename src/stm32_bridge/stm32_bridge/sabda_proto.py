"""Protokol biner link Raspberry Pi <-> STM32 robot SABDA.

Harus identik dengan firmware/sabda_stm32/App/protocol.c:
  | 0xAA | 0x55 | LEN | MSG_ID | SEQ | PAYLOAD | CRC16 lo | CRC16 hi |
  CRC16-CCITT (poly 0x1021, init 0xFFFF) atas LEN..payload, little-endian.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Iterator, List, Optional

SYNC1, SYNC2 = 0xAA, 0x55
MAX_PAYLOAD = 64

# Pi -> STM32
HEARTBEAT = 0x01
MOTOR_PWM = 0x11
ENC_RESET = 0x33
ESTOP = 0x40
ESTOP_RESET = 0x41
# STM32 -> Pi
STATUS = 0x81
ENCODER = 0x82
ULTRASONIC = 0x83
IMU = 0x84
BATTERY = 0x85
ACK = 0x8F

ACK_RESULT = {0: "OK", 1: "DITOLAK", 2: "PESAN TIDAK DIKENAL", 3: "PANJANG SALAH"}
STATUS_BITS = {0: "FAILSAFE", 1: "ESTOP", 2: "MOTOR_EN", 3: "IMU_OK", 4: "CALIB_OK"}


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode(msg_id: int, seq: int, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload {len(payload)} > {MAX_PAYLOAD}")
    body = bytes([len(payload), msg_id & 0xFF, seq & 0xFF]) + payload
    return bytes([SYNC1, SYNC2]) + body + struct.pack("<H", crc16(body))


@dataclass
class Frame:
    msg_id: int
    seq: int
    payload: bytes


class Parser:
    """Parser byte-per-byte, sama dengan state machine di firmware."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self.crc_errors = 0
        self.frames_ok = 0

    def feed(self, data: bytes) -> Iterator[Frame]:
        self._buf.extend(data)
        while True:
            frame = self._try_parse()
            if frame is None:
                return
            yield frame

    def _try_parse(self) -> Optional[Frame]:
        buf = self._buf
        while True:
            start = buf.find(bytes([SYNC1, SYNC2]))
            if start < 0:
                # simpan 0xAA terakhir, mungkin awal frame berikutnya
                del buf[: max(0, len(buf) - 1) if buf[-1:] == bytes([SYNC1]) else len(buf)]
                return None
            del buf[:start]
            if len(buf) < 3:
                return None
            length = buf[2]
            if length > MAX_PAYLOAD:
                self.crc_errors += 1
                del buf[:2]
                continue
            total = length + 7
            if len(buf) < total:
                return None
            body = bytes(buf[2 : 5 + length])
            (rx_crc,) = struct.unpack_from("<H", buf, 5 + length)
            if rx_crc == crc16(body):
                del buf[:total]
                self.frames_ok += 1
                return Frame(body[1], body[2], body[3:])
            self.crc_errors += 1
            del buf[:2]


# ---- pembuat pesan Pi -> STM32 -----------------------------------------

def motor_pwm(seq: int, left_pm: int, right_pm: int, duration_ms: int) -> bytes:
    """Duty per mil (-1000..1000); berhenti otomatis setelah duration_ms (maks 5000)."""
    clamp = lambda v, lo, hi: max(lo, min(hi, int(v)))
    payload = struct.pack("<hhH", clamp(left_pm, -1000, 1000), clamp(right_pm, -1000, 1000),
                          clamp(duration_ms, 0, 5000))
    return encode(MOTOR_PWM, seq, payload)


# ---- pembaca pesan STM32 -> Pi -----------------------------------------

def decode(frame: Frame) -> dict:
    p = frame.payload
    if frame.msg_id == STATUS and len(p) == 9:
        flags, crc_err, rx_frames, uptime = struct.unpack("<BHHI", p)
        names: List[str] = [n for bit, n in STATUS_BITS.items() if flags & (1 << bit)]
        return {"type": "STATUS", "flags": names, "crc_errors": crc_err,
                "rx_frames": rx_frames, "uptime_ms": uptime}
    if frame.msg_id == ENCODER and len(p) == 12:
        left, right, t_ms = struct.unpack("<iiI", p)
        return {"type": "ENCODER", "left": left, "right": right, "t_ms": t_ms}
    if frame.msg_id == ULTRASONIC and len(p) == 11:
        *mm, mask = struct.unpack("<5HB", p)
        return {"type": "ULTRASONIC",
                "m": [mm[i] / 1000.0 if mask & (1 << i) else None for i in range(5)]}
    if frame.msg_id == IMU and len(p) == 34:
        v = struct.unpack("<16hbB", p)
        acc, gyr, mag, eul, quat = v[0:3], v[3:6], v[6:9], v[9:12], v[12:16]
        cal = v[17]
        return {"type": "IMU",
                "acc_ms2": [a / 100.0 for a in acc],          # 100 LSB = 1 m/s^2
                "gyr_dps": [g / 16.0 for g in gyr],           # 16 LSB = 1 dps
                "mag_uT": [m / 16.0 for m in mag],            # 16 LSB = 1 uT
                "euler_deg": {"heading": eul[0] / 16.0, "roll": eul[1] / 16.0, "pitch": eul[2] / 16.0},
                "quat_wxyz": [q / 16384.0 for q in quat],     # 2^14 LSB = 1
                "temp_c": v[16],
                "calib": {"sys": cal >> 6 & 3, "gyr": cal >> 4 & 3, "acc": cal >> 2 & 3, "mag": cal & 3}}
    if frame.msg_id == BATTERY and len(p) == 4:
        pin_mv, vdda_mv = struct.unpack("<HH", p)
        return {"type": "BATTERY", "pin_mv": pin_mv, "vdda_mv": vdda_mv}
    if frame.msg_id == ACK and len(p) == 3:
        msg_id, seq, result = struct.unpack("<BBB", p)
        return {"type": "ACK", "for": msg_id, "seq": seq,
                "result": ACK_RESULT.get(result, str(result))}
    return {"type": f"0x{frame.msg_id:02X}", "raw": p.hex()}
