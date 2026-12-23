/*
 * main.c - Firmware STM32 robot SABDA (SB-01), Nucleo-F446RE.
 * Logika aplikasi ada di App/ (board, link, motor, encoder, app).
 */
#include "main.h"
#include "board.h"
#include "app.h"

int main(void)
{
    HAL_Init();
    board_init();
    app_init();
    app_loop();
}

/* printf -> USART2 (Virtual COM ST-LINK) */
int __io_putchar(int ch)
{
    uint8_t c = (uint8_t)ch;
    HAL_UART_Transmit(&huart2, &c, 1, 10);
    return ch;
}

void Error_Handler(void)
{
    __disable_irq();
    /* Pastikan motor mati: EN LOW (PC8) langsung lewat register */
    GPIOC->BSRR = GPIO_PIN_8 << 16;
    for (;;) {
        GPIOA->ODR ^= GPIO_PIN_5;               /* LED kedip sangat cepat */
        for (volatile uint32_t i = 0; i < 300000u; i++) { }
    }
}
