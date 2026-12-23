#include "protocol.h"
#include <string.h>

enum { ST_SYNC1, ST_SYNC2, ST_LEN, ST_ID, ST_SEQ, ST_PAYLOAD, ST_CRC_LO, ST_CRC_HI };

uint16_t proto_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

void proto_parser_init(proto_parser_t *p)
{
    memset(p, 0, sizeof(*p));
    p->state = ST_SYNC1;
}

static uint16_t frame_crc(const proto_frame_t *f)
{
    uint8_t buf[3 + PROTO_MAX_PAYLOAD];
    buf[0] = f->len;
    buf[1] = f->id;
    buf[2] = f->seq;
    memcpy(&buf[3], f->payload, f->len);
    return proto_crc16(buf, (size_t)f->len + 3u);
}

bool proto_parser_feed(proto_parser_t *p, uint8_t byte)
{
    switch (p->state) {
    case ST_SYNC1:
        if (byte == PROTO_SYNC1) p->state = ST_SYNC2;
        break;
    case ST_SYNC2:
        /* 0xAA 0xAA 0x55: tetap anggap 0xAA kedua sebagai awal frame */
        p->state = (byte == PROTO_SYNC2) ? ST_LEN : (byte == PROTO_SYNC1 ? ST_SYNC2 : ST_SYNC1);
        break;
    case ST_LEN:
        if (byte > PROTO_MAX_PAYLOAD) {          /* panjang mustahil: buang */
            p->crc_errors++;
            p->state = ST_SYNC1;
        } else {
            p->frame.len = byte;
            p->state = ST_ID;
        }
        break;
    case ST_ID:
        p->frame.id = byte;
        p->state = ST_SEQ;
        break;
    case ST_SEQ:
        p->frame.seq = byte;
        p->idx = 0;
        p->state = (p->frame.len == 0) ? ST_CRC_LO : ST_PAYLOAD;
        break;
    case ST_PAYLOAD:
        p->frame.payload[p->idx++] = byte;
        if (p->idx >= p->frame.len) p->state = ST_CRC_LO;
        break;
    case ST_CRC_LO:
        p->crc_lo = byte;
        p->state = ST_CRC_HI;
        break;
    case ST_CRC_HI: {
        p->state = ST_SYNC1;
        uint16_t rx = (uint16_t)(p->crc_lo | (byte << 8));
        if (rx == frame_crc(&p->frame)) {
            p->frames_ok++;
            return true;
        }
        p->crc_errors++;
        break;
    }
    default:
        p->state = ST_SYNC1;
        break;
    }
    return false;
}

size_t proto_encode(uint8_t id, uint8_t seq, const uint8_t *payload, uint8_t len,
                    uint8_t *out)
{
    if (len > PROTO_MAX_PAYLOAD) return 0;
    out[0] = PROTO_SYNC1;
    out[1] = PROTO_SYNC2;
    out[2] = len;
    out[3] = id;
    out[4] = seq;
    if (len) memcpy(&out[5], payload, len);
    uint16_t crc = proto_crc16(&out[2], (size_t)len + 3u);
    out[5 + len] = (uint8_t)crc;
    out[6 + len] = (uint8_t)(crc >> 8);
    return (size_t)len + PROTO_OVERHEAD;
}
