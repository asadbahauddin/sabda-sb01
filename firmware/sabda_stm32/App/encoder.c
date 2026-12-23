#include "encoder.h"
#include "board.h"

#define ENC_LEFT_INVERT   0
#define ENC_RIGHT_INVERT  0

static int32_t right_acc;     /* akumulasi 32-bit untuk TIM3 16-bit */
static uint16_t right_last;

void encoder_init(void)
{
    encoder_reset();
}

void encoder_update(void)
{
    uint16_t now = (uint16_t)__HAL_TIM_GET_COUNTER(&htim3);
    right_acc += (int16_t)(uint16_t)(now - right_last);   /* selisih bertanda, aman saat wrap */
    right_last = now;
}

void encoder_reset(void)
{
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    __HAL_TIM_SET_COUNTER(&htim3, 0);
    right_last = 0;
    right_acc = 0;
}

int32_t encoder_left(void)
{
    int32_t v = (int32_t)__HAL_TIM_GET_COUNTER(&htim2);
    return ENC_LEFT_INVERT ? -v : v;
}

int32_t encoder_right(void)
{
    return ENC_RIGHT_INVERT ? -right_acc : right_acc;
}
