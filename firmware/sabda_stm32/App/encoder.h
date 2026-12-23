/*
 * encoder.h - Hitungan quadrature (x4) dua roda.
 * ENC1 (TIM2, 32-bit) = kiri, ENC2 (TIM3, 16-bit, diperluas ke 32-bit) = kanan.
 * encoder_update() wajib dipanggil minimal tiap 20 ms (aman sampai ~1,6 juta tick/s).
 */
#ifndef SABDA_ENCODER_H
#define SABDA_ENCODER_H

#include <stdint.h>

void    encoder_init(void);
void    encoder_update(void);
void    encoder_reset(void);
int32_t encoder_left(void);
int32_t encoder_right(void);

#endif
