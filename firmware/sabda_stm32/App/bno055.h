/*
 * bno055.h - BNO055 di I2C2 (PB10 SCL, PC12 SDA), mode NDOF, dibaca 50 Hz.
 * Inisialisasi berupa state machine non-blocking: bno055_update() dipanggil
 * tiap putaran loop dan tidak pernah menunggu lebih dari satu transaksi I2C.
 * Jika sensor hilang/error, otomatis dicoba ulang tiap 1 detik.
 */
#ifndef SABDA_BNO055_H
#define SABDA_BNO055_H

#include <stdint.h>
#include <stdbool.h>

/* Nilai mentah (LSB) sesuai register BNO055, UNIT_SEL = 0:
 * acc 100 LSB = 1 m/s^2, gyr 16 LSB = 1 dps, mag 16 LSB = 1 uT,
 * eul 16 LSB = 1 derajat (heading, roll, pitch), quat 16384 LSB = 1 (w,x,y,z). */
typedef struct {
    int16_t acc[3];
    int16_t mag[3];
    int16_t gyr[3];
    int16_t eul[3];
    int16_t quat[4];
    int8_t  temp_c;
    uint8_t calib;      /* bit 7-6 sys, 5-4 gyr, 3-2 acc, 1-0 mag (0..3) */
    uint32_t t_ms;      /* waktu bacaan terakhir */
} bno055_data_t;

void bno055_init(void);
/* Return true jika ada bacaan baru pada panggilan ini */
bool bno055_update(uint32_t now_ms);
bool bno055_ok(void);
const bno055_data_t *bno055_data(void);
uint8_t bno055_addr(void);      /* 0x28/0x29 setelah terdeteksi, 0 jika belum */
uint16_t bno055_errors(void);
/* Diagnostik: scan alamat 0x08..0x77 di I2C2 (blocking ~0,3 s). Return jumlah ditemukan. */
int bno055_bus_scan(uint8_t *found, int max);

#endif
