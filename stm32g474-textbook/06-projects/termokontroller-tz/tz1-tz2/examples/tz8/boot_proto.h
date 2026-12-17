#ifndef TZ8_BOOT_PROTO_H
#define TZ8_BOOT_PROTO_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ТЗ-8: учебный UART-протокол recovery-bootloader, чистая логика без HAL.
   Это НЕ замена A/B из модуля 10: образ пишется в единственный app-слот,
   обрыв оставит устройство в recovery, а не на старой прошивке.
   Канонический вариант с откатом — ../../../../10-bootloader-ota/.

   Манифест 16 байт: "TZ8U", size u32 LE, crc32 u32 LE, version u32 LE.
   Пакет данных: 'D', seq u16 LE, offset u32 LE, len u16 LE (1..256,
   кратно 8 кроме последнего), payload, crc16 Modbus по заголовку+payload.
   Финиш: 'E', size u32 LE, crc32 u32 LE, crc16 первых 9 байт.
   Ответ 7 байт: ACK 0x79/NACK 0x1F, seq u16 LE, next_offset u32 LE.
   CRC — целостность, не подлинность: подпись проверяется отдельным слоем
   до признания образа валидным. */

#define BOOT_MANIFEST_SIZE 16U
#define BOOT_PACKET_HEADER_SIZE 9U
#define BOOT_PACKET_MAX_DATA 256U
#define BOOT_PACKET_MAX_SIZE (BOOT_PACKET_HEADER_SIZE + BOOT_PACKET_MAX_DATA + 2U)
#define BOOT_FINISH_SIZE 11U
#define BOOT_RESPONSE_SIZE 7U
#define BOOT_ACK 0x79U
#define BOOT_NACK 0x1FU
#define BOOT_SEQ_MANIFEST 0xFFFFU
#define BOOT_SEQ_FINISH 0xFFFEU

typedef struct {
    uint32_t image_size;
    uint32_t image_crc32;
    uint32_t version;
} boot_manifest_t;

typedef enum {
    BOOT_PKT_REJECT = 0, /* NACK, состояние не менять */
    BOOT_PKT_ACCEPT,     /* записать payload во Flash, затем commit */
    BOOT_PKT_DUPLICATE   /* уже записан: ACK без повторной записи */
} boot_packet_action_t;

typedef struct {
    bool active;
    boot_manifest_t manifest;
    uint32_t next_offset;
    uint16_t next_seq;
    uint32_t crc_state; /* внутренний CRC32 до финального XOR */
} boot_rx_t;

uint16_t boot_crc16(const uint8_t *data, size_t len);
uint32_t boot_crc32(const uint8_t *data, size_t len);
bool boot_manifest_decode(const uint8_t in[BOOT_MANIFEST_SIZE],
                          uint32_t app_capacity, uint32_t min_version,
                          boot_manifest_t *out);
bool boot_rx_begin(boot_rx_t *rx, const boot_manifest_t *m);

/* Проверка пакета без изменения состояния. payload указывает внутрь frame
   и действителен только пока жив frame. После успешной записи во Flash
   вызывающий обязан вызвать boot_rx_commit() ровно один раз. */
boot_packet_action_t boot_rx_check_packet(const boot_rx_t *rx,
                                          const uint8_t *frame, size_t len,
                                          const uint8_t **payload,
                                          uint16_t *payload_len,
                                          uint16_t *seq);
bool boot_rx_commit(boot_rx_t *rx, const uint8_t *payload, uint16_t len);
bool boot_rx_finish_ok(const boot_rx_t *rx, const uint8_t *frame, size_t len);
void boot_make_response(bool ack, uint16_t seq, uint32_t next_offset,
                        uint8_t out[BOOT_RESPONSE_SIZE]);
#endif
