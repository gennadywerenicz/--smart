#include "file_rx.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_log.h"

static const char *TAG = "file_rx";

/* Предел файла: видео с дешёвой ловушки на десятки мегабайт по ESP-NOW
 * будет идти часами и забьёт FAT Мозга. Настраивай осознанно. */
#define FILE_RX_MAX_SIZE (32 * 1024 * 1024)

static FILE *s_file;
static uint8_t *s_bitmap;
static char s_path[96];
static uint16_t s_file_id;
static uint8_t s_eye_id;
static uint32_t s_total_size;
static uint32_t s_total_chunks;
static uint16_t s_chunk_size;
static uint32_t s_expected_crc32;
static uint32_t s_received;
static bool s_is_photo;

void file_rx_reset(void)
{
    if (s_file != NULL) {
        fclose(s_file);
        s_file = NULL;
    }
    free(s_bitmap);
    s_bitmap = NULL;
    s_received = 0;
}

esp_err_t file_rx_begin(uint8_t eye_id, const perimetr_file_begin_t *begin)
{
    file_rx_reset();
    if (begin->total_size == 0 || begin->total_size > FILE_RX_MAX_SIZE ||
        begin->total_chunks == 0 ||
        begin->chunk_size != PERIMETR_PHOTO_CHUNK) {
        ESP_LOGW(TAG, "Отклоняю файл: размер %lu", (unsigned long)begin->total_size);
        return ESP_ERR_INVALID_ARG;
    }

    /* Имя файла приходит по радио: оставляем только безопасные символы,
     * чтобы Глаз не мог записать файл куда попало путями вида ../ */
    char safe_name[PERIMETR_FILE_NAME_MAX];
    size_t j = 0;
    for (size_t i = 0; i < PERIMETR_FILE_NAME_MAX - 1 && begin->name[i]; i++) {
        char c = begin->name[i];
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
            (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
            safe_name[j++] = c;
        } else {
            safe_name[j++] = '_';
        }
    }
    safe_name[j] = '\0';
    if (j == 0) {
        strncpy(safe_name, "file.bin", sizeof(safe_name));
    }

    snprintf(s_path, sizeof(s_path), "/storage/eye%u_%s", eye_id, safe_name);
    s_file = fopen(s_path, "wb+");
    if (s_file == NULL) {
        ESP_LOGE(TAG, "Не могу создать %s", s_path);
        return ESP_FAIL;
    }
    s_bitmap = calloc((begin->total_chunks + 7) / 8, 1);
    if (s_bitmap == NULL) {
        file_rx_reset();
        return ESP_ERR_NO_MEM;
    }

    s_file_id = begin->file_id;
    s_eye_id = eye_id;
    s_total_size = begin->total_size;
    s_total_chunks = begin->total_chunks;
    s_chunk_size = begin->chunk_size;
    s_expected_crc32 = begin->crc32;
    s_is_photo = (begin->kind == 0);
    s_received = 0;
    ESP_LOGI(TAG, "Файл от Глаза %u: %s, %lu байт, %lu кусков",
             eye_id, s_path, (unsigned long)s_total_size,
             (unsigned long)s_total_chunks);
    return ESP_OK;
}

void file_rx_chunk(const perimetr_file_chunk_t *chunk, uint16_t payload_len)
{
    if (s_file == NULL || chunk->file_id != s_file_id ||
        chunk->chunk_index >= s_total_chunks) {
        return;
    }
    uint16_t header = 6;  /* file_id + chunk_index */
    if (payload_len < header) {
        return;
    }
    size_t data_len = payload_len - header;
    size_t offset = (size_t)chunk->chunk_index * s_chunk_size;
    if (offset + data_len > s_total_size) {
        data_len = s_total_size - offset;
    }
    if (fseek(s_file, (long)offset, SEEK_SET) != 0) {
        return;
    }
    fwrite(chunk->data, 1, data_len, s_file);

    uint8_t mask = 1 << (chunk->chunk_index % 8);
    if (!(s_bitmap[chunk->chunk_index / 8] & mask)) {
        s_bitmap[chunk->chunk_index / 8] |= mask;
        s_received++;
    }
}

int file_rx_finish(perimetr_file_nack_t *nack_out)
{
    if (s_file == NULL) {
        return -1;
    }
    fflush(s_file);
    memset(nack_out, 0, sizeof(*nack_out));
    nack_out->file_id = s_file_id;

    uint32_t missing = 0;
    for (uint32_t i = 0; i < s_total_chunks; i++) {
        if (!(s_bitmap[i / 8] & (1 << (i % 8)))) {
            if (missing < PERIMETR_FILE_NACK_MAX) {
                nack_out->missing[missing] = i;
            }
            missing++;
        }
    }
    nack_out->missing_count = missing;
    if (missing > 0) {
        ESP_LOGI(TAG, "Файл: принято %lu/%lu, дозапрашиваю %lu",
                 (unsigned long)s_received, (unsigned long)s_total_chunks,
                 (unsigned long)missing);
        return (int)missing;
    }

    /* CRC32 сверяем чтением файла потоково. */
    if (fseek(s_file, 0, SEEK_SET) != 0) {
        return -1;
    }
    uint32_t crc = 0xFFFFFFFF;
    uint8_t buf[512];
    size_t read;
    while ((read = fread(buf, 1, sizeof(buf), s_file)) > 0) {
        for (size_t i = 0; i < read; i++) {
            crc ^= buf[i];
            for (int bit = 0; bit < 8; bit++) {
                crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320 : crc >> 1;
            }
        }
    }
    crc ^= 0xFFFFFFFF;
    if (crc != s_expected_crc32) {
        ESP_LOGE(TAG, "Файл %s: CRC32 не сошёлся", s_path);
        return -1;
    }
    ESP_LOGI(TAG, "Файл принят целиком: %s", s_path);
    return 0;
}

bool file_rx_is_photo(void)
{
    return s_is_photo;
}

const char *file_rx_path(void)
{
    return s_path;
}

uint8_t file_rx_eye_id(void)
{
    return s_eye_id;
}
