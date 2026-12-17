/* Сниппет для STM32 HAL, не самостоятельная программа.
   Предполагается: huart1 настроен 115200 8N1, PA5 — выход светодиода.
   Команды построчно: LED_ON, LED_OFF, {"cmd":"led","val":1}
   Ответ всегда OK или ERR. Приём неблокирующий по одному байту в цикле;
   для боевого кода — прерывание/DMA и кольцевой буфер. */
#include "uart_proto.h"
#include <string.h>
/* #include "main.h"  -- в реальном проекте, даёт huart1 и HAL */

static void reply(UART_HandleTypeDef *huart, const char *s) {
    HAL_UART_Transmit(huart, (uint8_t *)s, (uint16_t)strlen(s), 100);
}
static void handle_line(UART_HandleTypeDef *huart, const char *line) {
    if (strcmp(line, "LED_ON") == 0 ||
        (strstr(line, "\"cmd\":\"led\"") && strstr(line, "\"val\":1"))) {
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET); reply(huart, "OK\n");
    } else if (strcmp(line, "LED_OFF") == 0 ||
               (strstr(line, "\"cmd\":\"led\"") && strstr(line, "\"val\":0"))) {
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET); reply(huart, "OK\n");
    } else reply(huart, "ERR\n");
    /* strstr-парсинг годится только для учебного стенда: он не проверяет
       структуру JSON. Дальше — jsmn (токенизатор, ~200 строк, MIT) или
       cJSON (удобнее, тяжелее, MIT), с проверкой полей и диапазонов. */
}
void uart_proto_poll(UART_HandleTypeDef *huart) {
    static char buf[96]; static line_rx_t rx; static int started;
    if (!started) { line_rx_init(&rx, buf, sizeof buf); started = 1; }
    uint8_t byte;
    if (HAL_UART_Receive(huart, &byte, 1, 0) == HAL_OK) {
        int r = line_rx_push(&rx, (char)byte);
        if (r == 1) handle_line(huart, buf);
        else if (r == -1) reply(huart, "ERR\n");
    }
}
void send_telemetry(UART_HandleTypeDef *huart, int32_t current_ma, int32_t temp_c) {
    char tx[64]; int n = format_telemetry_json(tx, sizeof tx, current_ma, temp_c);
    if (n > 0) HAL_UART_Transmit(huart, (uint8_t *)tx, (uint16_t)n, 100);
}
