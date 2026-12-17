#include "photo_rx.h"

#include <stdlib.h>
#include <string.h>

#include "esp_heap_caps.h"
#include "esp_log.h"

static const char *TAG = "photo_rx";

/* Предел размера фото: фотоловушка с JPEG больше 2 МБ для Telegram
 * и ESP-NOW всё равно неподъёмна по времени передачи. */
#define PHOTO_MAX_SIZE (2 * 1024 * 1024)

static uint8_t *s_buf;
static uint8_t *s_bitmap;       /* 1 бит на кусок: принят или нет */
static uint16_t s_photo_id;
static uint8_t s_eye_id;
static uint32_t s_total_size;
static uint16_t s_total_chunks;
static uint16_t s_chunk_size;
static uint32_t s_expected_crc32;
static uint16_t s_received;
static photo_rx_state_t s_state = PHOTO_RX_IDLE;

void photo_rx_reset(void)
{
    free(s_buf);
    free(s_bitmap);
    s_buf = NULL;
    s_bitmap = NULL;
    s_state = PHOTO_RX_IDLE;
    s_received = 0;
}

esp_err_t photo_rx_begin(uint8_t eye_id, const perimetr_photo_begin_t *begin)
{
    photo_rx_reset();
    if (begin->total_size == 0 || begin->total_size > PHOTO_MAX_SIZE ||
        begin->total_chunks == 0 ||
        begin->chunk_size != PERIMETR_PHOTO_CHUNK) {
        ESP_LOGW(TAG, "Отклоняю фото: размер %lu, кусков %u",
                 (unsigned long)begin->total_size, begin->total_chunks);
        s_state = PHOTO_RX_FAILED;
        return ESP_ERR_INVALID_ARG;
    }

    /* PSRAM Мозга (N16R8) - естественное место для буфера фото.
     * Если PSRAM нет, malloc честно упадёт и мы откажем, а не упадём сами. */
    s_buf = heap_caps_malloc(begin->total_size, MALLOC_CAP_SPIRAM);
    if (s_buf == NULL) {
        s_buf = malloc(begin->total_size);
    }
    s_bitmap = calloc((begin->total_chunks + 7) / 8, 1);
    if (s_buf == NULL || s_bitmap == NULL) {
        photo_rx_reset();
        s_state = PHOTO_RX_FAILED;
        return ESP_ERR_NO_MEM;
    }

    s_photo_id = begin->photo_id;
    s_eye_id = eye_id;
    s_total_size = begin->total_size;
    s_total_chunks = begin->total_chunks;
    s_chunk_size = begin->chunk_size;
    s_expected_crc32 = begin->crc32;
    s_received = 0;
    s_state = PHOTO_RX_RECEIVING;
    ESP_LOGI(TAG, "Фото от Глаза %u: %lu байт, %u кусков",
             eye_id, (unsigned long)s_total_size, s_total_chunks);
    return ESP_OK;
}

void photo_rx_chunk(const perimetr_photo_chunk_t *chunk, uint16_t payload_len)
{
    if (s_state != PHOTO_RX_RECEIVING || chunk->photo_id != s_photo_id ||
        chunk->chunk_index >= s_total_chunks) {
        return;
    }
    uint16_t header = 4;  /* photo_id + chunk_index */
    if (payload_len < header) {
        return;
    }
    size_t data_len = payload_len - header;
    size_t offset = (size_t)chunk->chunk_index * s_chunk_size;
    if (offset + data_len > s_total_size) {
        data_len = s_total_size - offset;  /* последний кусок короче */
    }
    memcpy(s_buf + offset, chunk->data, data_len);

    uint8_t mask = 1 << (chunk->chunk_index % 8);
    if (!(s_bitmap[chunk->chunk_index / 8] & mask)) {
        s_bitmap[chunk->chunk_index / 8] |= mask;
        s_received++;
    }
}

int photo_rx_finish(perimetr_photo_nack_t *nack_out)
{
    if (s_state != PHOTO_RX_RECEIVING) {
        return -1;
    }
    memset(nack_out, 0, sizeof(*nack_out));
    nack_out->photo_id = s_photo_id;

    int missing = 0;
    for (uint16_t i = 0; i < s_total_chunks; i++) {
        if (!(s_bitmap[i / 8] & (1 << (i % 8)))) {
            if (missing < PERIMETR_NACK_MAX) {
                nack_out->missing[missing] = i;
            }
            missing++;
        }
    }
    nack_out->missing_count = (uint16_t)missing;

    if (missing > 0) {
        ESP_LOGI(TAG, "Фото: принято %u/%u, дозапрашиваю %d кусков",
                 s_received, s_total_chunks, missing);
        return missing;
    }

    uint32_t crc = perimetr_crc32(s_buf, s_total_size);
    if (crc != s_expected_crc32) {
        ESP_LOGE(TAG, "Фото: CRC32 не сошёлся, файл битый");
        s_state = PHOTO_RX_FAILED;
        return -1;
    }
    s_state = PHOTO_RX_COMPLETE;
    ESP_LOGI(TAG, "Фото принято целиком: %lu байт", (unsigned long)s_total_size);
    return 0;
}

photo_rx_state_t photo_rx_state(void)
{
    return s_state;
}

const uint8_t *photo_rx_data(size_t *len)
{
    if (len != NULL) {
        *len = (s_state == PHOTO_RX_COMPLETE) ? s_total_size : 0;
    }
    return s_buf;
}

uint8_t photo_rx_eye_id(void)
{
    return s_eye_id;
}
