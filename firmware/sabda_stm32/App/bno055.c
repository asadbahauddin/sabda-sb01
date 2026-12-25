#include "bno055.h"
#include "stm32f4xx_hal.h"

#define REG_CHIP_ID     0x00
#define REG_PAGE_ID     0x07
#define REG_DATA_START  0x08   /* ACC_DATA_X_LSB */
#define REG_TEMP        0x34
#define REG_CALIB_STAT  0x35
#define REG_SYS_STATUS  0x39
#define REG_UNIT_SEL    0x3B
#define REG_OPR_MODE    0x3D
#define REG_PWR_MODE    0x3E
#define REG_SYS_TRIGGER 0x3F
#define CHIP_ID_VALUE   0xA0
#define MODE_CONFIG     0x00
#define MODE_NDOF       0x0C

#define READ_LEN        (REG_CALIB_STAT - REG_DATA_START + 1)   /* 46 byte */
#define PERIOD_MS       20u                                      /* 50 Hz */
#define I2C_TIMEOUT_MS  10u

typedef enum { ST_PROBE, ST_TO_CONFIG, ST_SETUP, ST_TO_NDOF, ST_RUN } state_t;

static I2C_HandleTypeDef hi2c2;
static state_t state;
static uint32_t t_next;
static uint8_t addr7;
static uint16_t errors;
static uint8_t fails;
static bno055_data_t data;

static void bus_recover(void)
{
    /* Bebaskan slave yang menahan SDA: 9 pulsa SCL manual lalu STOP */
    GPIO_InitTypeDef g = {0};
    HAL_I2C_DeInit(&hi2c2);
    g.Mode = GPIO_MODE_OUTPUT_OD; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Pin = GPIO_PIN_10; HAL_GPIO_Init(GPIOB, &g);   /* SCL */
    g.Pin = GPIO_PIN_12; HAL_GPIO_Init(GPIOC, &g);   /* SDA */
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_12, GPIO_PIN_SET);
    for (int i = 0; i < 9; i++) {
        HAL_GPIO_WritePin(GPIOB, GPIO_PIN_10, GPIO_PIN_RESET);
        for (volatile int d = 0; d < 200; d++) { }
        HAL_GPIO_WritePin(GPIOB, GPIO_PIN_10, GPIO_PIN_SET);
        for (volatile int d = 0; d < 200; d++) { }
    }
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_12, GPIO_PIN_RESET);
    for (volatile int d = 0; d < 200; d++) { }
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_12, GPIO_PIN_SET);
}

static void i2c_setup(void)
{
    __HAL_RCC_I2C2_CLK_ENABLE();
    __HAL_RCC_I2C2_FORCE_RESET();
    __HAL_RCC_I2C2_RELEASE_RESET();

    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_AF_OD;
    g.Pull = GPIO_NOPULL;                 /* pull-up 4,7k ke 3,3 V ada di PCB */
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF4_I2C2;
    g.Pin = GPIO_PIN_10; HAL_GPIO_Init(GPIOB, &g);
    g.Pin = GPIO_PIN_12; HAL_GPIO_Init(GPIOC, &g);

    hi2c2.Instance = I2C2;
    hi2c2.Init.ClockSpeed = 100000;   /* 100 kHz: lebih tahan kabel jumper & pull-up lemah */
    hi2c2.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c2.Init.OwnAddress1 = 0;
    hi2c2.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c2.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c2.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c2.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;   /* BNO055 memakai clock stretching */
    HAL_I2C_Init(&hi2c2);
}

static bool rd(uint8_t reg, uint8_t *buf, uint16_t n)
{
    return HAL_I2C_Mem_Read(&hi2c2, (uint16_t)(addr7 << 1), reg, I2C_MEMADD_SIZE_8BIT,
                            buf, n, I2C_TIMEOUT_MS) == HAL_OK;
}

static bool wr(uint8_t reg, uint8_t v)
{
    return HAL_I2C_Mem_Write(&hi2c2, (uint16_t)(addr7 << 1), reg, I2C_MEMADD_SIZE_8BIT,
                             &v, 1, I2C_TIMEOUT_MS) == HAL_OK;
}

static void fail(uint32_t now)
{
    errors++;
    if (state == ST_RUN && ++fails < 5) return;     /* toleransi gangguan sesaat */
    fails = 0;
    state = ST_PROBE;
    addr7 = 0;
    t_next = now + 1000u;
    bus_recover();
    i2c_setup();
}

void bno055_init(void)
{
    i2c_setup();
    state = ST_PROBE;
    t_next = 700u;          /* BNO055 butuh ~650 ms setelah power-on */
}

static inline int16_t le16(const uint8_t *b) { return (int16_t)(b[0] | (b[1] << 8)); }

bool bno055_update(uint32_t now)
{
    if ((int32_t)(now - t_next) < 0) return false;
    uint8_t v;

    switch (state) {
    case ST_PROBE: {
        static const uint8_t cand[2] = { 0x28, 0x29 };
        for (int i = 0; i < 2; i++) {
            addr7 = cand[i];
            if (rd(REG_CHIP_ID, &v, 1) && v == CHIP_ID_VALUE) {
                if (!wr(REG_OPR_MODE, MODE_CONFIG)) break;
                state = ST_TO_CONFIG;
                t_next = now + 25u;                  /* waktu pindah ke CONFIG: 19 ms */
                return false;
            }
        }
        addr7 = 0;
        t_next = now + 1000u;
        return false;
    }
    case ST_TO_CONFIG:
        if (!wr(REG_PAGE_ID, 0) || !wr(REG_PWR_MODE, 0x00) ||
            !wr(REG_SYS_TRIGGER, 0x00) || !wr(REG_UNIT_SEL, 0x00)) { fail(now); return false; }
        state = ST_SETUP;
        t_next = now + 10u;
        return false;
    case ST_SETUP:
        if (!wr(REG_OPR_MODE, MODE_NDOF)) { fail(now); return false; }
        state = ST_TO_NDOF;
        t_next = now + 20u;                          /* CONFIG -> mode operasi: 7 ms */
        return false;
    case ST_TO_NDOF:
        state = ST_RUN;
        t_next = now;
        /* fallthrough */
    case ST_RUN: {
        uint8_t b[READ_LEN];
        t_next = now + PERIOD_MS;
        if (!rd(REG_DATA_START, b, READ_LEN)) { fail(now); return false; }
        fails = 0;
        for (int i = 0; i < 3; i++) {
            data.acc[i] = le16(&b[0x08 - REG_DATA_START + 2 * i]);
            data.mag[i] = le16(&b[0x0E - REG_DATA_START + 2 * i]);
            data.gyr[i] = le16(&b[0x14 - REG_DATA_START + 2 * i]);
            data.eul[i] = le16(&b[0x1A - REG_DATA_START + 2 * i]);
        }
        for (int i = 0; i < 4; i++) data.quat[i] = le16(&b[0x20 - REG_DATA_START + 2 * i]);
        data.temp_c = (int8_t)b[REG_TEMP - REG_DATA_START];
        data.calib = b[REG_CALIB_STAT - REG_DATA_START];
        data.t_ms = now;
        return true;
    }
    }
    return false;
}

int bno055_bus_scan(uint8_t *found, int max)
{
    int n = 0;
    for (uint8_t a = 0x08; a <= 0x77 && n < max; a++)
        if (HAL_I2C_IsDeviceReady(&hi2c2, (uint16_t)(a << 1), 1, 2) == HAL_OK) found[n++] = a;
    return n;
}

bool bno055_ok(void) { return state == ST_RUN; }
const bno055_data_t *bno055_data(void) { return &data; }
uint8_t bno055_addr(void) { return state == ST_RUN ? addr7 : 0; }
uint16_t bno055_errors(void) { return errors; }
