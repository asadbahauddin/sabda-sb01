#include "board.h"
#include "main.h"

UART_HandleTypeDef huart1, huart2;
DMA_HandleTypeDef  hdma_usart1_rx, hdma_usart1_tx;
TIM_HandleTypeDef  htim1, htim12, htim2, htim3;
bool board_clock_hse;

/* ---------------------------------------------------------------- clock */

/* 180 MHz: VCO in 2 MHz, VCO out 360 MHz, SYSCLK = 360/2, Q = 360/8 = 45 MHz.
 * AHB 180, APB1 45 (timer 90), APB2 90 (timer 180). Over-drive wajib di 180 MHz. */
static bool clock_config(bool use_hse)
{
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};

    __HAL_RCC_PWR_CLK_ENABLE();
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

    if (use_hse) {
        osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
        osc.HSEState = RCC_HSE_BYPASS;          /* MCO ST-LINK 8 MHz */
        osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
        osc.PLL.PLLM = 4;
    } else {
        osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
        osc.HSIState = RCC_HSI_ON;
        osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
        osc.PLL.PLLSource = RCC_PLLSOURCE_HSI;
        osc.PLL.PLLM = 8;                       /* 16 MHz / 8 = 2 MHz */
    }
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLN = 180;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLQ = 8;
    osc.PLL.PLLR = 2;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK) return false;
    if (HAL_PWREx_EnableOverDrive() != HAL_OK) return false;

    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV4;
    clk.APB2CLKDivider = RCC_HCLK_DIV2;
    return HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_5) == HAL_OK;
}

/* ----------------------------------------------------------------- gpio */

static void gpio_af(GPIO_TypeDef *port, uint32_t pins, uint32_t af, uint32_t pull)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pins;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = pull;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = af;
    HAL_GPIO_Init(port, &g);
}

static void gpio_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOH_CLK_ENABLE();

    /* Motor mati sebelum apa pun dikonfigurasi */
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_8, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);

    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Pull = GPIO_PULLDOWN;
    g.Pin = GPIO_PIN_8;                 /* MOTOR_EN */
    HAL_GPIO_Init(GPIOC, &g);
    g.Pull = GPIO_NOPULL;
    g.Pin = GPIO_PIN_5;                 /* LED LD2 */
    HAL_GPIO_Init(GPIOA, &g);

    g.Mode = GPIO_MODE_INPUT;           /* B1 user button (aktif LOW) */
    g.Pin = GPIO_PIN_13;
    HAL_GPIO_Init(GPIOC, &g);
}

/* ----------------------------------------------------------------- uart */

static void uart_init(void)
{
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_DMA2_CLK_ENABLE();

    gpio_af(GPIOA, GPIO_PIN_9 | GPIO_PIN_10, GPIO_AF7_USART1, GPIO_PULLUP);
    gpio_af(GPIOA, GPIO_PIN_2 | GPIO_PIN_3, GPIO_AF7_USART2, GPIO_PULLUP);

    hdma_usart1_rx.Instance = DMA2_Stream2;
    hdma_usart1_rx.Init.Channel = DMA_CHANNEL_4;
    hdma_usart1_rx.Init.Direction = DMA_PERIPH_TO_MEMORY;
    hdma_usart1_rx.Init.PeriphInc = DMA_PINC_DISABLE;
    hdma_usart1_rx.Init.MemInc = DMA_MINC_ENABLE;
    hdma_usart1_rx.Init.PeriphDataAlignment = DMA_PDATAALIGN_BYTE;
    hdma_usart1_rx.Init.MemDataAlignment = DMA_MDATAALIGN_BYTE;
    hdma_usart1_rx.Init.Mode = DMA_CIRCULAR;
    hdma_usart1_rx.Init.Priority = DMA_PRIORITY_HIGH;
    hdma_usart1_rx.Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    if (HAL_DMA_Init(&hdma_usart1_rx) != HAL_OK) Error_Handler();
    __HAL_LINKDMA(&huart1, hdmarx, hdma_usart1_rx);

    hdma_usart1_tx.Instance = DMA2_Stream7;
    hdma_usart1_tx.Init = hdma_usart1_rx.Init;
    hdma_usart1_tx.Init.Direction = DMA_MEMORY_TO_PERIPH;
    hdma_usart1_tx.Init.Mode = DMA_NORMAL;
    hdma_usart1_tx.Init.Priority = DMA_PRIORITY_MEDIUM;
    if (HAL_DMA_Init(&hdma_usart1_tx) != HAL_OK) Error_Handler();
    __HAL_LINKDMA(&huart1, hdmatx, hdma_usart1_tx);

    HAL_NVIC_SetPriority(DMA2_Stream2_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(DMA2_Stream2_IRQn);
    HAL_NVIC_SetPriority(DMA2_Stream7_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(DMA2_Stream7_IRQn);
    HAL_NVIC_SetPriority(USART1_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);

    huart1.Instance = USART1;
    huart1.Init.BaudRate = 230400;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&huart1) != HAL_OK) Error_Handler();

    huart2.Instance = USART2;
    huart2.Init = huart1.Init;
    huart2.Init.BaudRate = 115200;
    if (HAL_UART_Init(&huart2) != HAL_OK) Error_Handler();
}

/* ------------------------------------------------------------ pwm motor */

static void pwm_timer_init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t arr,
                           uint32_t ch_a, uint32_t ch_b)
{
    h->Instance = inst;
    h->Init.Prescaler = 0;
    h->Init.CounterMode = TIM_COUNTERMODE_UP;
    h->Init.Period = arr;
    h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    h->Init.RepetitionCounter = 0;
    h->Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_PWM_Init(h) != HAL_OK) Error_Handler();

    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 0;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    oc.OCNPolarity = TIM_OCNPOLARITY_HIGH;
    oc.OCFastMode = TIM_OCFAST_DISABLE;
    oc.OCIdleState = TIM_OCIDLESTATE_RESET;    /* output LOW saat break/idle */
    oc.OCNIdleState = TIM_OCNIDLESTATE_RESET;
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, ch_a) != HAL_OK) Error_Handler();
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, ch_b) != HAL_OK) Error_Handler();
    HAL_TIM_PWM_Start(h, ch_a);                /* TIM1: HAL juga menyalakan MOE */
    HAL_TIM_PWM_Start(h, ch_b);
}

static void pwm_init(void)
{
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_TIM12_CLK_ENABLE();
    gpio_af(GPIOA, GPIO_PIN_8 | GPIO_PIN_11, GPIO_AF1_TIM1, GPIO_PULLDOWN);
    gpio_af(GPIOB, GPIO_PIN_14 | GPIO_PIN_15, GPIO_AF9_TIM12, GPIO_PULLDOWN);
    pwm_timer_init(&htim1, TIM1, PWM_M1_ARR, TIM_CHANNEL_1, TIM_CHANNEL_4);
    pwm_timer_init(&htim12, TIM12, PWM_M2_ARR, TIM_CHANNEL_1, TIM_CHANNEL_2);
}

/* -------------------------------------------------------------- encoder */

static void encoder_timer_init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t arr)
{
    h->Instance = inst;
    h->Init.Prescaler = 0;
    h->Init.CounterMode = TIM_COUNTERMODE_UP;
    h->Init.Period = arr;
    h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    h->Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;

    TIM_Encoder_InitTypeDef e = {0};
    e.EncoderMode = TIM_ENCODERMODE_TI12;      /* x4: hitung tepi A dan B */
    e.IC1Polarity = TIM_ICPOLARITY_RISING;
    e.IC1Selection = TIM_ICSELECTION_DIRECTTI;
    e.IC1Prescaler = TIM_ICPSC_DIV1;
    e.IC1Filter = 6;
    e.IC2Polarity = TIM_ICPOLARITY_RISING;
    e.IC2Selection = TIM_ICSELECTION_DIRECTTI;
    e.IC2Prescaler = TIM_ICPSC_DIV1;
    e.IC2Filter = 6;
    if (HAL_TIM_Encoder_Init(h, &e) != HAL_OK) Error_Handler();
    HAL_TIM_Encoder_Start(h, TIM_CHANNEL_ALL);
}

static void encoder_init(void)
{
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    /* Pull-up 10k ke 3,3 V sudah ada di PCB */
    gpio_af(GPIOA, GPIO_PIN_0 | GPIO_PIN_1, GPIO_AF1_TIM2, GPIO_NOPULL);
    gpio_af(GPIOA, GPIO_PIN_6 | GPIO_PIN_7, GPIO_AF2_TIM3, GPIO_NOPULL);
    encoder_timer_init(&htim2, TIM2, 0xFFFFFFFFu);
    encoder_timer_init(&htim3, TIM3, 0xFFFFu);
}

/* ------------------------------------------------------------------ api */

void board_init(void)
{
    board_clock_hse = clock_config(true);
    if (!board_clock_hse && !clock_config(false)) Error_Handler();
    gpio_init();
    uart_init();
    pwm_init();
    encoder_init();
}

void board_led(bool on)
{
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

void board_motor_enable(bool on)
{
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_8, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
