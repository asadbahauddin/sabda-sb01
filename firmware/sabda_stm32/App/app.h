/*
 * app.h - Loop utama firmware SABDA (bare-metal, tanpa RTOS).
 *
 * Aturan keselamatan (docs/desain_firmware_stm32.md bagian 4):
 *  - Tidak ada frame valid selama FAILSAFE_MS -> motor berhenti, EN LOW.
 *  - Saat boot motor mati sampai frame valid pertama.
 *  - MOTOR_PWM berhenti sendiri setelah duration_ms (maks 5000 ms).
 *  - ESTOP latched sampai ESTOP_RESET.
 */
#ifndef SABDA_APP_H
#define SABDA_APP_H

#define FAILSAFE_MS        200u
#define PWM_MAX_DURATION   5000u
#define STATUS_PERIOD_MS   100u   /* 10 Hz */
#define ENCODER_PERIOD_MS  20u    /* 50 Hz */
#define ULTRASONIC_PERIOD_MS 100u /* 10 Hz (nilai terbaru tiap sensor) */
#define BATTERY_PERIOD_MS  200u   /* 5 Hz, rata-rata 40 sampel */
#define DEBUG_PERIOD_MS    1000u

void app_init(void);
void app_loop(void);   /* tidak pernah kembali */

#endif
