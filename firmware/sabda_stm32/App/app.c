#include "app.h"
#include "board.h"
#include "link.h"
#include "motor.h"
#include "encoder.h"
#include "bno055.h"
#include "ultrasonic.h"
#include "battery.h"
#include <stdio.h>

static uint32_t last_rx_ms;        /* frame valid terakhir */
static bool     rx_seen;           /* sudah pernah terima frame sejak boot */
static bool     estop;
static uint32_t pwm_deadline_ms;   /* MOTOR_PWM aktif sampai waktu ini */
static bool     pwm_active;

static bool failsafe_active(uint32_t now)
{
    return !rx_seen || (now - last_rx_ms) > FAILSAFE_MS;
}

static void send_ack(const proto_frame_t *f, uint8_t result)
{
    uint8_t p[3] = { f->id, f->seq, result };
    link_send(MSG_ACK, p, sizeof p);
}

static void stop_motion(void)
{
    pwm_active = false;
    motor_stop_all();
}

static void on_frame(const proto_frame_t *f)
{
    uint32_t now = HAL_GetTick();
    last_rx_ms = now;
    rx_seen = true;

    switch (f->id) {
    case MSG_HEARTBEAT:
        break;                                   /* cukup memperbarui last_rx_ms */

    case MSG_MOTOR_PWM: {
        if (f->len != 6) { send_ack(f, ACK_BAD_LENGTH); break; }
        if (estop)       { send_ack(f, ACK_REJECTED);   break; }
        int16_t l = (int16_t)get_u16(&f->payload[0]);
        int16_t r = (int16_t)get_u16(&f->payload[2]);
        uint16_t dur = get_u16(&f->payload[4]);
        if (dur > PWM_MAX_DURATION) dur = PWM_MAX_DURATION;
        if (dur == 0 || (l == 0 && r == 0)) {
            stop_motion();
        } else {
            motor_set(MOTOR_LEFT, l);
            motor_set(MOTOR_RIGHT, r);
            motor_enable(true);
            pwm_active = true;
            pwm_deadline_ms = now + dur;
        }
        send_ack(f, ACK_OK);
        break;
    }

    case MSG_ENC_RESET:
        encoder_reset();
        send_ack(f, ACK_OK);
        break;

    case MSG_ESTOP:
        estop = true;
        stop_motion();
        send_ack(f, ACK_OK);
        break;

    case MSG_ESTOP_RESET:
        estop = false;
        send_ack(f, ACK_OK);
        break;

    default:
        send_ack(f, ACK_UNKNOWN_MSG);
        break;
    }
}

static uint8_t status_flags(uint32_t now)
{
    uint8_t fl = 0;
    if (failsafe_active(now)) fl |= STATUS_FAILSAFE;
    if (estop)                fl |= STATUS_ESTOP;
    if (motor_is_enabled())   fl |= STATUS_MOTOR_EN;
    if (bno055_ok())          fl |= STATUS_IMU_OK;
    return fl;
}

static void send_imu(void)
{
    const bno055_data_t *d = bno055_data();
    uint8_t p[34], *q = p;
    for (int i = 0; i < 3; i++) { put_u16(q, (uint16_t)d->acc[i]); q += 2; }
    for (int i = 0; i < 3; i++) { put_u16(q, (uint16_t)d->gyr[i]); q += 2; }
    for (int i = 0; i < 3; i++) { put_u16(q, (uint16_t)d->mag[i]); q += 2; }
    for (int i = 0; i < 3; i++) { put_u16(q, (uint16_t)d->eul[i]); q += 2; }
    for (int i = 0; i < 4; i++) { put_u16(q, (uint16_t)d->quat[i]); q += 2; }
    *q++ = (uint8_t)d->temp_c;
    *q++ = d->calib;
    link_send(MSG_IMU, p, sizeof p);
}

static void send_ultrasonic(void)
{
    uint8_t p[2 * US_COUNT + 1];
    for (int i = 0; i < US_COUNT; i++) put_u16(&p[2 * i], ultrasonic_mm(i));
    p[2 * US_COUNT] = ultrasonic_valid_mask();
    link_send(MSG_ULTRASONIC, p, sizeof p);
}

static void send_battery(void)
{
    uint8_t p[4];
    put_u16(&p[0], battery_pin_mv());
    put_u16(&p[2], battery_vdda_mv());
    link_send(MSG_BATTERY, p, sizeof p);
}

static void send_status(uint32_t now)
{
    const proto_parser_t *st = link_stats();
    uint8_t p[9];
    p[0] = status_flags(now);
    put_u16(&p[1], st->crc_errors);
    put_u16(&p[3], st->frames_ok);
    put_u32(&p[5], now);
    link_send(MSG_STATUS, p, sizeof p);
}

static void send_encoder(uint32_t now)
{
    uint8_t p[12];
    put_u32(&p[0], (uint32_t)encoder_left());
    put_u32(&p[4], (uint32_t)encoder_right());
    put_u32(&p[8], now);
    link_send(MSG_ENCODER, p, sizeof p);
}

/* LED: nyala terus = E-STOP, kedip cepat 5 Hz = failsafe, kedip lambat 1 Hz = normal */
static void update_led(uint32_t now)
{
    bool on;
    if (estop)                    on = true;
    else if (failsafe_active(now)) on = (now / 100u) % 2u;
    else                          on = (now / 500u) % 2u;
    board_led(on);
}

void app_init(void)
{
    motor_init();
    encoder_init();
    link_init();
    bno055_init();
    ultrasonic_init();
    battery_init();
    printf("\r\nSABDA STM32 fw tahap 2 | clock %s %lu Hz\r\n",
           board_clock_hse ? "HSE" : "HSI (cadangan)", (unsigned long)HAL_RCC_GetSysClockFreq());
    /* Diagnostik sekali saat boot (motor masih mati): siapa saja di I2C2? */
    HAL_Delay(700);                                   /* tunggu BNO055 siap */
    uint8_t found[16];
    int n = bno055_bus_scan(found, 16);
    printf("I2C2 scan: SCL=%d SDA=%d, %d perangkat:", HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_10),
           HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_12), n);
    for (int i = 0; i < n; i++) printf(" 0x%02X", found[i]);
    printf("\r\n");
}

void app_loop(void)
{
    uint32_t t_status = 0, t_enc = 0, t_dbg = 0, t_us = 0;

    for (;;) {
        uint32_t now = HAL_GetTick();

        link_poll(on_frame);
        encoder_update();

        /* --- keselamatan: dievaluasi setiap putaran loop --- */
        if (failsafe_active(now) || estop) {
            if (motor_is_enabled() || pwm_active) stop_motion();
        } else if (pwm_active && (int32_t)(now - pwm_deadline_ms) >= 0) {
            stop_motion();
        }

        if (bno055_update(now)) send_imu();          /* 50 Hz bila sensor ok */
        ultrasonic_update(now);
        if (battery_update(now, BATTERY_PERIOD_MS)) send_battery();

        if (now - t_enc >= ENCODER_PERIOD_MS)  { t_enc = now;    send_encoder(now); }
        if (now - t_status >= STATUS_PERIOD_MS) { t_status = now; send_status(now); }
        if (now - t_us >= ULTRASONIC_PERIOD_MS) { t_us = now;    send_ultrasonic(); }
        link_flush();

        if (now - t_dbg >= DEBUG_PERIOD_MS) {
            t_dbg = now;
            const proto_parser_t *st = link_stats();
            printf("t=%lus flags=0x%02X encL=%ld encR=%ld pwm=%d/%d rx_ok=%u crc_err=%u\r\n",
                   (unsigned long)(now / 1000u), status_flags(now),
                   (long)encoder_left(), (long)encoder_right(),
                   motor_get(MOTOR_LEFT), motor_get(MOTOR_RIGHT),
                   st->frames_ok, st->crc_errors);
            const bno055_data_t *b = bno055_data();
            if (bno055_ok())
                printf("  IMU@0x%02X head=%d.%d roll=%d pitch=%d deg acc=%d,%d,%d cm/s2 calib S%u G%u A%u M%u T=%dC err=%u\r\n",
                       bno055_addr(), b->eul[0] / 16, (b->eul[0] % 16) * 10 / 16, b->eul[1] / 16, b->eul[2] / 16,
                       b->acc[0], b->acc[1], b->acc[2],
                       (b->calib >> 6) & 3, (b->calib >> 4) & 3, (b->calib >> 2) & 3, b->calib & 3,
                       b->temp_c, bno055_errors());
            else
                printf("  IMU: BNO055 tidak terdeteksi (err=%u)\r\n", bno055_errors());
            printf("  US mm: %u %u %u %u %u (valid 0x%02X)\r\n",
                   ultrasonic_mm(0), ultrasonic_mm(1), ultrasonic_mm(2), ultrasonic_mm(3), ultrasonic_mm(4),
                   ultrasonic_valid_mask());
            printf("  BATT PA4=%u mV VDDA=%u mV (~%u mV aki @1/11)\r\n",
                   battery_pin_mv(), battery_vdda_mv(), battery_pin_mv() * 11u);
        }
        update_led(now);
    }
}
