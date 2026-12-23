#include "ultrasonic.h"
#include "stm32f4xx_hal.h"

#define ECHO_MIN_US   116u     /* ~2 cm */
#define ECHO_MAX_US   23300u   /* ~4 m  */

static TIM_HandleTypeDef htim4, htim8;

/* status capture per sensor, ditulis ISR */
static volatile uint16_t rise_t[US_COUNT];
static volatile uint16_t width_us[US_COUNT];
static volatile uint8_t  phase[US_COUNT];   /* 0 idle, 1 menunggu naik, 2 menunggu turun, 3 selesai */

static uint16_t dist_mm[US_COUNT];
static uint8_t  valid_mask;
static int      cur = -1;
static uint32_t t_slot;

static GPIO_TypeDef *const echo_port[US_COUNT] = { GPIOB, GPIOB, GPIOB, GPIOB, GPIOC };
static const uint16_t echo_pin[US_COUNT] = { GPIO_PIN_6, GPIO_PIN_7, GPIO_PIN_8, GPIO_PIN_9, GPIO_PIN_7 };
static const uint16_t trig_pin[US_COUNT] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_3, GPIO_PIN_4 };

static void ic_timer(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t psc,
                     const uint32_t *ch, int nch)
{
    h->Instance = inst;
    h->Init.Prescaler = psc;                    /* 1 MHz -> 1 tick = 1 us */
    h->Init.CounterMode = TIM_COUNTERMODE_UP;
    h->Init.Period = 0xFFFF;
    h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    h->Init.RepetitionCounter = 0;
    h->Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
    HAL_TIM_IC_Init(h);

    TIM_IC_InitTypeDef ic = {0};
    ic.ICPolarity = TIM_ICPOLARITY_BOTHEDGE;
    ic.ICSelection = TIM_ICSELECTION_DIRECTTI;
    ic.ICPrescaler = TIM_ICPSC_DIV1;
    ic.ICFilter = 4;
    for (int i = 0; i < nch; i++) {
        HAL_TIM_IC_ConfigChannel(h, &ic, ch[i]);
        HAL_TIM_IC_Start_IT(h, ch[i]);
    }
}

void ultrasonic_init(void)
{
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_TIM4_CLK_ENABLE();
    __HAL_RCC_TIM8_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    /* TRIG: output, LOW */
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3 | GPIO_PIN_4, GPIO_PIN_RESET);
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3 | GPIO_PIN_4;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOC, &g);

    /* ECHO: AF input capture. Pull-down agar sensor yang belum dipasang terbaca LOW. */
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLDOWN;
    g.Pin = GPIO_PIN_6 | GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9;
    g.Alternate = GPIO_AF2_TIM4;
    HAL_GPIO_Init(GPIOB, &g);
    g.Pin = GPIO_PIN_7;
    g.Alternate = GPIO_AF3_TIM8;
    HAL_GPIO_Init(GPIOC, &g);

    static const uint32_t ch4[4] = { TIM_CHANNEL_1, TIM_CHANNEL_2, TIM_CHANNEL_3, TIM_CHANNEL_4 };
    static const uint32_t ch8[1] = { TIM_CHANNEL_2 };
    ic_timer(&htim4, TIM4, 90 - 1, ch4, 4);     /* APB1 timer clock 90 MHz */
    ic_timer(&htim8, TIM8, 180 - 1, ch8, 1);    /* APB2 timer clock 180 MHz */

    HAL_NVIC_SetPriority(TIM4_IRQn, 3, 0);
    HAL_NVIC_EnableIRQ(TIM4_IRQn);
    HAL_NVIC_SetPriority(TIM8_CC_IRQn, 3, 0);
    HAL_NVIC_EnableIRQ(TIM8_CC_IRQn);
}

static void on_edge(int i, uint16_t cap)
{
    bool high = HAL_GPIO_ReadPin(echo_port[i], echo_pin[i]) == GPIO_PIN_SET;
    if (high && phase[i] == 1) {
        rise_t[i] = cap;
        phase[i] = 2;
    } else if (!high && phase[i] == 2) {
        width_us[i] = (uint16_t)(cap - rise_t[i]);
        phase[i] = 3;
    }
}

void ultrasonic_tim4_isr(void)
{
    uint32_t sr = TIM4->SR;
    if (sr & TIM_SR_CC1IF) on_edge(0, (uint16_t)TIM4->CCR1);   /* baca CCR juga membersihkan flag */
    if (sr & TIM_SR_CC2IF) on_edge(1, (uint16_t)TIM4->CCR2);
    if (sr & TIM_SR_CC3IF) on_edge(2, (uint16_t)TIM4->CCR3);
    if (sr & TIM_SR_CC4IF) on_edge(3, (uint16_t)TIM4->CCR4);
    TIM4->SR = ~(sr & (TIM_SR_CC1OF | TIM_SR_CC2OF | TIM_SR_CC3OF | TIM_SR_CC4OF));
}

void ultrasonic_tim8_isr(void)
{
    uint32_t sr = TIM8->SR;
    if (sr & TIM_SR_CC2IF) on_edge(4, (uint16_t)TIM8->CCR2);
    TIM8->SR = ~(sr & TIM_SR_CC2OF);
}

static void finish(int i)
{
    uint16_t w = width_us[i];
    if (phase[i] == 3 && w >= ECHO_MIN_US && w <= ECHO_MAX_US) {
        dist_mm[i] = (uint16_t)(((uint32_t)w * 343u) / 2000u);   /* c = 343 m/s, pulang-pergi */
        valid_mask |= (uint8_t)(1u << i);
    } else {
        dist_mm[i] = 0;
        valid_mask &= (uint8_t)~(1u << i);
    }
    phase[i] = 0;
}

static void trigger(int i)
{
    phase[i] = 1;
    HAL_GPIO_WritePin(GPIOC, trig_pin[i], GPIO_PIN_SET);
    uint16_t t0 = (uint16_t)TIM4->CNT;
    while ((uint16_t)((uint16_t)TIM4->CNT - t0) < 12u) { }    /* pulsa >= 10 us */
    HAL_GPIO_WritePin(GPIOC, trig_pin[i], GPIO_PIN_RESET);
}

void ultrasonic_update(uint32_t now)
{
    if (cur >= 0 && (now - t_slot) < US_SLOT_MS) return;
    if (cur >= 0) finish(cur);
    cur = (cur + 1) % US_COUNT;
    t_slot = now;
    trigger(cur);
}

uint16_t ultrasonic_mm(int i) { return (i >= 0 && i < US_COUNT) ? dist_mm[i] : 0; }
uint8_t ultrasonic_valid_mask(void) { return valid_mask; }
