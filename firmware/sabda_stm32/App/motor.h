/*
 * motor.h - Dua motor DC via BTS7960 (RPWM = maju, LPWM = mundur).
 * Duty dalam per mil: -1000 (mundur penuh) .. +1000 (maju penuh).
 *
 * MOTOR_LEFT/RIGHT dipetakan ke M1/M2 PCB. Jika arah atau sisi terbalik saat
 * uji roda diangkat, ubah MOTOR_x_INVERT / tukar indeks di motor.c.
 */
#ifndef SABDA_MOTOR_H
#define SABDA_MOTOR_H

#include <stdint.h>
#include <stdbool.h>

typedef enum { MOTOR_LEFT = 0, MOTOR_RIGHT = 1 } motor_id_t;

void    motor_init(void);
void    motor_set(motor_id_t m, int16_t permille);   /* tidak menyalakan EN */
void    motor_stop_all(void);                        /* duty 0 + EN LOW */
void    motor_enable(bool on);
bool    motor_is_enabled(void);
int16_t motor_get(motor_id_t m);

#endif
