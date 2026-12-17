#pragma once

/*
 * Протокол «ПЕРИМЕТРА» поверх ESP-NOW.
 *
 * Почему не голая структура, как в исходном примере:
 *  - magic и version отсекают чужие/старые пакеты;
 *  - payload_len и проверка длины не дают читать за границей буфера;
 *  - seq позволяет отличать повтор от нового события;
 *  - CRC16 ловит повреждение пакета;
 *  - отправитель определяется по MAC-адресу ESP-NOW, а не по полю nodeId,
 *    которое любой может подделать.
 *
 * Размер пакета ограничен 250 байтами: это предел ESP-NOW v1,
 * который работает на всех ESP32/ESP32-C3/ESP32-S3.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PERIMETR_MAGIC_0        'P'
#define PERIMETR_MAGIC_1        'R'
#define PERIMETR_PROTOCOL_VER   2
#define PERIMETR_MAX_PACKET     250
#define PERIMETR_MAX_PAYLOAD    200
#define PERIMETR_PHOTO_CHUNK    192
#define PERIMETR_MAX_NODES      32
#define PERIMETR_BRAIN_ID       0
#define PERIMETR_BROADCAST_ID   0xFF

typedef enum {
    PERIMETR_MSG_DISCOVERY   = 10,  /* новый блок ищет Мозг (только в окне привязки) */
    PERIMETR_MSG_PAIR_ACK    = 13,  /* Мозг назначил ID и канал */
    PERIMETR_MSG_TRIGGER     = 1,   /* PIR Глаза сработал */
    PERIMETR_MSG_TAMPER      = 2,   /* вскрытие Глаза */
    PERIMETR_MSG_HEARTBEAT   = 3,   /* блок жив */
    PERIMETR_MSG_STATUS      = 11,  /* входы/выходы Узла изменились */
    PERIMETR_MSG_COMMAND     = 12,  /* Мозг -> Узел: выходы */
    PERIMETR_MSG_ACK         = 20,  /* подтверждение события/команды */
    PERIMETR_MSG_PHOTO_BEGIN = 4,
    PERIMETR_MSG_PHOTO_CHUNK = 5,
    PERIMETR_MSG_PHOTO_END   = 6,
    PERIMETR_MSG_PHOTO_NACK  = 7,   /* Мозг -> Глаз: список потерянных кусков */
    PERIMETR_MSG_PHOTO_DONE  = 8,   /* Мозг принял фото целиком */
    PERIMETR_MSG_FILE_BEGIN  = 30,  /* Глаз C3 -> Мозг: файл с SD ловушки */
    PERIMETR_MSG_FILE_CHUNK  = 31,
    PERIMETR_MSG_FILE_END    = 32,
    PERIMETR_MSG_FILE_NACK   = 33,  /* Мозг -> Глаз: потерянные куски файла */
    PERIMETR_MSG_FILE_DONE   = 34,  /* Мозг принял файл, CRC сошёлся */
} perimetr_msg_type_t;

typedef enum {
    PERIMETR_DEV_EYE     = 0,
    PERIMETR_DEV_GATES   = 1,
    PERIMETR_DEV_PUMP    = 2,
    PERIMETR_DEV_HEATER  = 3,
    PERIMETR_DEV_LIGHT   = 4,
    PERIMETR_DEV_SENSORS = 5,
} perimetr_device_type_t;

/* Заголовок каждого пакета. packed: одинаковая раскладка на C3 и S3. */
typedef struct __attribute__((packed)) {
    uint8_t  magic[2];
    uint8_t  version;
    uint8_t  type;
    uint8_t  src_id;
    uint8_t  dst_id;
    uint16_t seq;
    uint16_t payload_len;
    uint16_t crc16;       /* считается при crc16 = 0 */
    uint8_t  payload[PERIMETR_MAX_PAYLOAD];
} perimetr_packet_t;

#define PERIMETR_HEADER_SIZE 12

typedef struct __attribute__((packed)) {
    uint8_t device_type;
    uint8_t fw_major;
    uint8_t fw_minor;
    uint8_t capabilities;
} perimetr_discovery_t;

typedef struct __attribute__((packed)) {
    uint8_t assigned_id;
    uint8_t channel;      /* канал Wi-Fi/ESP-NOW, на котором живёт Мозг */
} perimetr_pair_ack_t;

typedef struct __attribute__((packed)) {
    uint16_t battery_mv;  /* 0 = не измеряется */
    uint8_t  inputs;
    uint8_t  outputs;
    uint32_t uptime_s;
} perimetr_status_t;

typedef struct __attribute__((packed)) {
    uint8_t  output_mask;
    uint32_t pulse_ms;    /* 0 = держать, >0 = выключить через это время */
} perimetr_command_t;

typedef struct __attribute__((packed)) {
    uint16_t acked_seq;
    uint8_t  result;      /* 0 = OK */
} perimetr_ack_t;

typedef struct __attribute__((packed)) {
    uint16_t photo_id;
    uint32_t total_size;
    uint16_t total_chunks;
    uint16_t chunk_size;
    uint32_t crc32;       /* CRC32 всего JPEG */
} perimetr_photo_begin_t;

typedef struct __attribute__((packed)) {
    uint16_t photo_id;
    uint16_t chunk_index;
    uint8_t  data[PERIMETR_PHOTO_CHUNK];
} perimetr_photo_chunk_t;

typedef struct __attribute__((packed)) {
    uint16_t photo_id;
    uint16_t received_chunks;
    uint16_t total_chunks;
} perimetr_photo_end_t;

/* Список потерянных кусков: максимум 32 индекса за один пакет. */
#define PERIMETR_NACK_MAX 32
typedef struct __attribute__((packed)) {
    uint16_t photo_id;
    uint16_t missing_count;                    /* сколько всего потеряно */
    uint16_t missing[PERIMETR_NACK_MAX];       /* первые из них */
} perimetr_photo_nack_t;

/* Собрать пакет в out. Возвращает полную длину пакета или 0 при ошибке. */
size_t perimetr_packet_build(perimetr_packet_t *out,
                             uint8_t type, uint8_t src_id, uint8_t dst_id,
                             uint16_t seq,
                             const void *payload, uint16_t payload_len);

/* Проверить принятый пакет: длина, magic, версия, CRC.
 * true = пакету можно верить настолько, насколько вообще можно верить радио. */
bool perimetr_packet_valid(const uint8_t *data, size_t len);

uint16_t perimetr_crc16(const uint8_t *data, size_t len);
uint32_t perimetr_crc32(const uint8_t *data, size_t len);

const char *perimetr_device_type_name(uint8_t device_type);

/* Передача файла с SD фотоловушки (Глаз на C3).
 * Видео может быть мегабайтами, поэтому индексы кусков 32-битные,
 * а Мозг пишет файл потоково в FAT, не держа его целиком в памяти. */
#define PERIMETR_FILE_NAME_MAX 48
typedef struct __attribute__((packed)) {
    uint16_t file_id;
    uint32_t total_size;
    uint32_t total_chunks;
    uint16_t chunk_size;
    uint32_t crc32;
    uint8_t  kind;        /* 0 = фото, 1 = видео, 2 = прочее */
    char     name[PERIMETR_FILE_NAME_MAX];
} perimetr_file_begin_t;

typedef struct __attribute__((packed)) {
    uint16_t file_id;
    uint32_t chunk_index;
    uint8_t  data[PERIMETR_PHOTO_CHUNK];
} perimetr_file_chunk_t;

typedef struct __attribute__((packed)) {
    uint16_t file_id;
    uint32_t total_chunks;
} perimetr_file_end_t;

#define PERIMETR_FILE_NACK_MAX 16
typedef struct __attribute__((packed)) {
    uint16_t file_id;
    uint32_t missing_count;
    uint32_t missing[PERIMETR_FILE_NACK_MAX];
} perimetr_file_nack_t;
