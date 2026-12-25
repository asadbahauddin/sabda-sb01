/*
 * battery.h - monitor tegangan aki lewat PA4 (ADC1_IN4).
 * PCB D10: 24V BUS -- 10k --+-- PA4, 1k + zener 3V3 + 100nF ke GND (rasio nominal 1/11).
 * Firmware hanya mengukur tegangan PIN (mV) yang dikoreksi dengan VREFINT
 * (VDDA sebenarnya); rasio pembagi dikalibrasi di Pi (stm32_bridge), jadi
 * kalibrasi ulang tidak perlu flash ulang.
 */
#ifndef SABDA_BATTERY_H
#define SABDA_BATTERY_H

#include <stdint.h>
#include <stdbool.h>

#define BATT_SAMPLE_MS  5u     /* satu sampel tiap 5 ms */

void battery_init(void);
/* Panggil tiap putaran loop. Return true bila rata-rata jendela baru tersedia. */
bool battery_update(uint32_t now_ms, uint32_t window_ms);
uint16_t battery_pin_mv(void);   /* rata-rata tegangan di PA4 (mV) */
uint16_t battery_vdda_mv(void);  /* VDDA terukur dari VREFINT (mV) */

#endif
