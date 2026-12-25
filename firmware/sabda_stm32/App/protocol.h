/*
 * protocol.h - Frame biner link Raspberry Pi <-> STM32 (robot SABDA)
 *
 * Format frame:
 *   | 0xAA | 0x55 | LEN | MSG_ID | SEQ | PAYLOAD (LEN byte) | CRC16 lo | CRC16 hi |
 *   CRC16-CCITT (poly 0x1021, init 0xFFFF, tanpa refleksi) dihitung dari LEN s.d.
 *   byte terakhir payload. Semua angka multi-byte little-endian.
 *
 * Modul ini tidak bergantung pada HAL agar logikanya sama dengan
 * implementasi Python (tools/sabda_proto.py) yang diuji di laptop.
 */
#ifndef SABDA_PROTOCOL_H
#define SABDA_PROTOCOL_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#define PROTO_SYNC1        0xAAu
#define PROTO_SYNC2        0x55u
#define PROTO_MAX_PAYLOAD  64u
#define PROTO_OVERHEAD     7u   /* sync(2) + len + id + seq + crc(2) */
#define PROTO_MAX_FRAME    (PROTO_MAX_PAYLOAD + PROTO_OVERHEAD)

/* Pi -> STM32 */
enum {
    MSG_HEARTBEAT   = 0x01,
    MSG_MOTOR_PWM   = 0x11, /* int16 left_pm, int16 right_pm, uint16 duration_ms */
    MSG_ENC_RESET   = 0x33,
    MSG_ESTOP       = 0x40,
    MSG_ESTOP_RESET = 0x41,
};

/* STM32 -> Pi */
enum {
    MSG_STATUS  = 0x81, /* uint8 flags, uint16 crc_errors, uint16 rx_frames, uint32 uptime_ms */
    MSG_ENCODER = 0x82, /* int32 left, int32 right, uint32 t_ms */
    MSG_ULTRASONIC = 0x83, /* uint16 mm[5] (US1..US5, 0 = tidak valid), uint8 valid_mask */
    MSG_IMU     = 0x84, /* int16 acc[3], gyr[3], mag[3], eul[3] (heading,roll,pitch), quat[4] (w,x,y,z),
                           int8 temp_c, uint8 calib -- nilai mentah BNO055 (lihat bno055.h) */
    MSG_BATTERY = 0x85, /* uint16 pin_mv (PA4, rata-rata), uint16 vdda_mv -- rasio pembagi dihitung di Pi */
    MSG_ACK     = 0x8F, /* uint8 msg_id, uint8 seq, uint8 result */
};

/* Hasil ACK */
enum {
    ACK_OK          = 0,
    ACK_REJECTED    = 1, /* mis. E-STOP aktif */
    ACK_UNKNOWN_MSG = 2,
    ACK_BAD_LENGTH  = 3,
};

/* Bit flag STATUS */
enum {
    STATUS_FAILSAFE   = 1u << 0,
    STATUS_ESTOP      = 1u << 1,
    STATUS_MOTOR_EN   = 1u << 2,
    STATUS_IMU_OK     = 1u << 3,
    STATUS_CALIB_OK   = 1u << 4,
};

typedef struct {
    uint8_t id;
    uint8_t seq;
    uint8_t len;
    uint8_t payload[PROTO_MAX_PAYLOAD];
} proto_frame_t;

typedef struct {
    uint8_t  state;
    uint8_t  idx;
    proto_frame_t frame;
    uint8_t  crc_lo;
    uint16_t crc_errors;
    uint16_t frames_ok;
} proto_parser_t;

uint16_t proto_crc16(const uint8_t *data, size_t len);

void proto_parser_init(proto_parser_t *p);

/* Masukkan satu byte. Return true jika satu frame valid baru selesai
 * (isi di p->frame, berlaku sampai byte berikutnya dimasukkan). */
bool proto_parser_feed(proto_parser_t *p, uint8_t byte);

/* Susun frame ke out (minimal PROTO_MAX_FRAME byte). Return panjang frame,
 * atau 0 jika payload terlalu panjang. */
size_t proto_encode(uint8_t id, uint8_t seq, const uint8_t *payload, uint8_t len,
                    uint8_t *out);

/* Bantu baca/tulis little-endian */
static inline void put_u16(uint8_t *b, uint16_t v) { b[0] = (uint8_t)v; b[1] = (uint8_t)(v >> 8); }
static inline void put_u32(uint8_t *b, uint32_t v) { put_u16(b, (uint16_t)v); put_u16(b + 2, (uint16_t)(v >> 16)); }
static inline uint16_t get_u16(const uint8_t *b) { return (uint16_t)(b[0] | (b[1] << 8)); }

#endif /* SABDA_PROTOCOL_H */
