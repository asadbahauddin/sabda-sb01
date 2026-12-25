#include "battery.h"
#include "stm32f4xx.h"

#define CH_BATT     4u
#define CH_VREFINT  17u
#define VREFINT_CAL (*(const uint16_t *)0x1FFF7A2Au)   /* raw VREFINT @ VDDA 3,3 V, 30 C */

static uint32_t acc_batt, acc_vref, n_acc, t_sample, t_window;
static uint16_t pin_mv, vdda_mv;

static uint16_t adc_read(uint32_t ch)
{
    ADC1->SQR3 = ch;                       /* SQ1 = ch, panjang urutan 1 (SQR1.L = 0) */
    ADC1->SR = 0;
    ADC1->CR2 |= ADC_CR2_SWSTART;
    for (uint32_t i = 0; i < 2000u && !(ADC1->SR & ADC_SR_EOC); i++) { }
    return (uint16_t)ADC1->DR;
}

void battery_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
    RCC->APB2ENR |= RCC_APB2ENR_ADC1EN;
    (void)RCC->APB2ENR;
    GPIOA->MODER |= (3u << (2u * 4u));     /* PA4 analog */
    GPIOA->PUPDR &= ~(3u << (2u * 4u));

    ADC->CCR = (ADC->CCR & ~ADC_CCR_ADCPRE) | ADC_CCR_ADCPRE_0 | ADC_CCR_TSVREFE; /* PCLK2/4 = 22,5 MHz */
    ADC1->CR1 = 0;                         /* 12 bit */
    ADC1->SQR1 = 0;
    ADC1->SMPR2 = (ADC1->SMPR2 & ~(7u << (3u * CH_BATT))) | (7u << (3u * CH_BATT));          /* 480 siklus */
    ADC1->SMPR1 = (ADC1->SMPR1 & ~(7u << (3u * (CH_VREFINT - 10u)))) | (7u << (3u * (CH_VREFINT - 10u)));
    ADC1->CR2 = ADC_CR2_ADON;
    for (volatile int i = 0; i < 2000; i++) { }   /* t_STAB ADC + VREFINT */
}

bool battery_update(uint32_t now, uint32_t window_ms)
{
    if (now - t_sample >= BATT_SAMPLE_MS) {
        t_sample = now;
        acc_batt += adc_read(CH_BATT);
        acc_vref += adc_read(CH_VREFINT);
        n_acc++;
    }
    if (now - t_window < window_ms || n_acc == 0) return false;
    t_window = now;
    uint32_t raw_b = acc_batt / n_acc, raw_v = acc_vref / n_acc;
    acc_batt = acc_vref = n_acc = 0;
    if (raw_v == 0) return false;
    vdda_mv = (uint16_t)(3300u * VREFINT_CAL / raw_v);
    pin_mv  = (uint16_t)((uint32_t)vdda_mv * raw_b / 4095u);
    return true;
}

uint16_t battery_pin_mv(void)  { return pin_mv; }
uint16_t battery_vdda_mv(void) { return vdda_mv; }
