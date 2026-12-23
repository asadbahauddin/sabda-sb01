#include "link.h"
#include "board.h"
#include <string.h>

#define RX_SIZE 256u
#define TX_SIZE 512u

static uint8_t rx_buf[RX_SIZE];
static uint16_t rx_tail;
static proto_parser_t parser;

static uint8_t tx_buf[2][TX_SIZE];
static uint16_t tx_len[2];
static uint8_t tx_fill;              /* buffer yang sedang diisi */
static volatile bool tx_busy;
static uint8_t tx_seq;

static void rx_start(void)
{
    rx_tail = 0;
    HAL_UART_Receive_DMA(&huart1, rx_buf, RX_SIZE);
}

void link_init(void)
{
    proto_parser_init(&parser);
    rx_start();
}

void link_poll(void (*cb)(const proto_frame_t *f))
{
    uint16_t head = (uint16_t)(RX_SIZE - __HAL_DMA_GET_COUNTER(&hdma_usart1_rx));
    if (head >= RX_SIZE) head = 0;
    while (rx_tail != head) {
        if (proto_parser_feed(&parser, rx_buf[rx_tail])) cb(&parser.frame);
        rx_tail = (uint16_t)((rx_tail + 1u) % RX_SIZE);
    }
}

bool link_send(uint8_t id, const uint8_t *payload, uint8_t len)
{
    bool ok = false;
    __disable_irq();
    uint16_t *n = &tx_len[tx_fill];
    if ((size_t)*n + len + PROTO_OVERHEAD <= TX_SIZE) {
        *n += (uint16_t)proto_encode(id, tx_seq++, payload, len, &tx_buf[tx_fill][*n]);
        ok = true;
    }
    __enable_irq();
    return ok;
}

void link_flush(void)
{
    __disable_irq();
    if (!tx_busy && tx_len[tx_fill] > 0) {
        uint8_t send = tx_fill;
        tx_fill ^= 1u;
        tx_len[tx_fill] = 0;
        tx_busy = true;
        __enable_irq();
        if (HAL_UART_Transmit_DMA(&huart1, tx_buf[send], tx_len[send]) != HAL_OK) tx_busy = false;
        return;
    }
    __enable_irq();
}

const proto_parser_t *link_stats(void) { return &parser; }

/* --------------------------------------------------------- HAL callback */

void HAL_UART_TxCpltCallback(UART_HandleTypeDef *h)
{
    if (h == &huart1) tx_busy = false;
}

/* Overrun/noise/framing: HAL menghentikan DMA RX, jadi mulai ulang. */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *h)
{
    if (h == &huart1) {
        __HAL_UART_CLEAR_OREFLAG(h);
        if (h->gState != HAL_UART_STATE_BUSY_TX) tx_busy = false;
        rx_start();
    }
}
