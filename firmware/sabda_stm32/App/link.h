/*
 * link.h - Transport UART1 ke Raspberry Pi.
 * RX: DMA circular 256 byte, dibaca dengan polling di loop utama (tanpa interrupt per byte).
 * TX: dua buffer bergantian; satu dikirim DMA, satu diisi frame berikutnya.
 */
#ifndef SABDA_LINK_H
#define SABDA_LINK_H

#include <stdbool.h>
#include "protocol.h"

void link_init(void);

/* Proses byte yang masuk; panggil cb untuk tiap frame valid. */
void link_poll(void (*cb)(const proto_frame_t *f));

/* Antre satu frame. Return false jika buffer penuh (frame dibuang). */
bool link_send(uint8_t id, const uint8_t *payload, uint8_t len);

/* Kirim buffer yang terisi jika DMA sedang menganggur. */
void link_flush(void);

const proto_parser_t *link_stats(void);

#endif
