#include "motor.h"
#include "board.h"

#define MOTOR_LEFT_INVERT   0
#define MOTOR_RIGHT_INVERT  0

typedef struct {
    TIM_HandleTypeDef *tim;
    uint32_t ch_fwd;     /* RPWM */
    uint32_t ch_rev;     /* LPWM */
    uint32_t arr;
    int8_t   invert;
} motor_hw_t;

static motor_hw_t hw[2];
static int16_t duty[2];
static bool enabled;

void motor_init(void)
{
    hw[MOTOR_LEFT]  = (motor_hw_t){ &htim1,  TIM_CHANNEL_1, TIM_CHANNEL_4, PWM_M1_ARR, MOTOR_LEFT_INVERT };
    hw[MOTOR_RIGHT] = (motor_hw_t){ &htim12, TIM_CHANNEL_1, TIM_CHANNEL_2, PWM_M2_ARR, MOTOR_RIGHT_INVERT };
    motor_stop_all();
}

void motor_set(motor_id_t m, int16_t permille)
{
    if (permille > 1000) permille = 1000;
    if (permille < -1000) permille = -1000;
    duty[m] = permille;

    const motor_hw_t *h = &hw[m];
    int32_t v = h->invert ? -permille : permille;
    uint32_t cmp = (uint32_t)((v < 0 ? -v : v) * (int32_t)(h->arr + 1u) / 1000);

    /* Satu sisi selalu 0 agar BTS7960 tidak pernah menerima RPWM & LPWM bersamaan */
    if (v >= 0) {
        __HAL_TIM_SET_COMPARE(h->tim, h->ch_rev, 0);
        __HAL_TIM_SET_COMPARE(h->tim, h->ch_fwd, cmp);
    } else {
        __HAL_TIM_SET_COMPARE(h->tim, h->ch_fwd, 0);
        __HAL_TIM_SET_COMPARE(h->tim, h->ch_rev, cmp);
    }
}

void motor_stop_all(void)
{
    motor_enable(false);
    motor_set(MOTOR_LEFT, 0);
    motor_set(MOTOR_RIGHT, 0);
}

void motor_enable(bool on)
{
    enabled = on;
    board_motor_enable(on);
}

bool motor_is_enabled(void) { return enabled; }
int16_t motor_get(motor_id_t m) { return duty[m]; }
