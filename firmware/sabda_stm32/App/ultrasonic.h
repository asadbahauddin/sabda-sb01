/*
 * ultrasonic.h - 5x HC-SR04.
 *   TRIG1..5 = PC0..PC4 (GPIO)
 *   ECHO1..4 = PB6..PB9 (TIM4 CH1..4 input capture), ECHO5 = PC7 (TIM8 CH2)
 *   Echo lewat pembagi 1k/2k di PCB (5 V -> 3,3 V).
 * Dipicu bergiliran (satu sensor per slot 25 ms) agar gema tidak saling
 * mengganggu: tiap sensor ~8 Hz, jangkauan maks ~4 m.
 * Urutan indeks = urutan nomor di PCB (US1..US5). Pemetaan ke posisi
 * (depan, depan kanan, ...) dilakukan di stm32_bridge.
 */
#ifndef SABDA_ULTRASONIC_H
#define SABDA_ULTRASONIC_H

#include <stdint.h>
#include <stdbool.h>

#define US_COUNT    5
#define US_SLOT_MS  25u

void ultrasonic_init(void);
void ultrasonic_update(uint32_t now_ms);
/* Jarak terakhir per sensor (mm), 0 jika tidak ada gema/di luar jangkauan */
uint16_t ultrasonic_mm(int i);
/* bit i = 1 jika bacaan sensor i valid */
uint8_t ultrasonic_valid_mask(void);

/* Dipanggil dari ISR (stm32f4xx_it.c) */
void ultrasonic_tim4_isr(void);
void ultrasonic_tim8_isr(void);

#endif
