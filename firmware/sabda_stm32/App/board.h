/*
 * board.h - Inisialisasi hardware robot SABDA (Nucleo-F446RE + PCB carrier Mekpro Rev 3.0)
 *
 * Pin (lihat docs/desain_firmware_stm32.md bagian 2):
 *   USART1  PA9 TX / PA10 RX  -> Raspberry Pi GPIO15/14, 230400 8N1, DMA2 S7/S2 ch4
 *   USART2  PA2 / PA3         -> debug VCP ST-LINK, 115200
 *   TIM1    PA8 CH1 / PA11 CH4  -> motor 1 RPWM / LPWM, 20 kHz
 *   TIM12   PB14 CH1 / PB15 CH2 -> motor 2 RPWM / LPWM, 20 kHz
 *   PC8     MOTOR_EN (R_EN+L_EN kedua BTS7960), pull-down di PCB
 *   TIM2    PA0 / PA1  -> encoder 1 (32-bit)
 *   TIM3    PA6 / PA7  -> encoder 2 (16-bit)
 *   PA5     LED LD2
 */
#ifndef SABDA_BOARD_H
#define SABDA_BOARD_H

#include <stdbool.h>
#include "stm32f4xx_hal.h"

#define PWM_M1_ARR   8999u   /* TIM1: 180 MHz / 9000 = 20 kHz */
#define PWM_M2_ARR   4499u   /* TIM12: 90 MHz / 4500 = 20 kHz */

extern UART_HandleTypeDef huart1;   /* link Pi */
extern UART_HandleTypeDef huart2;   /* debug */
extern DMA_HandleTypeDef  hdma_usart1_rx;
extern DMA_HandleTypeDef  hdma_usart1_tx;
extern TIM_HandleTypeDef  htim1, htim12, htim2, htim3;

/* true jika clock memakai HSE (8 MHz dari ST-LINK); false = cadangan HSI */
extern bool board_clock_hse;

void board_init(void);
void board_led(bool on);
void board_motor_enable(bool on);

#endif /* SABDA_BOARD_H */
