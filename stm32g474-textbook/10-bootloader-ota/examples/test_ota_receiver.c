#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "bootinfo.h"
#include "ota_receiver.h"

typedef struct {
    uint8_t slot[4096];
    bool erased;
    bool staged;
} fake_flash_t;

static bool fake_erase(void *ctx, unsigned slot)
{
    fake_flash_t *f = (fake_flash_t *)ctx;
    assert(slot == 1U);
    memset(f->slot, 0xFF, sizeof(f->slot));
    f->erased = true;
    return true;
}

static bool fake_write(void *ctx, unsigned slot, uint32_t offset,
                       const uint8_t *data, size_t len)
{
    fake_flash_t *f = (fake_flash_t *)ctx;
    assert(slot == 1U);
    memcpy(&f->slot[offset], data, len);
    return true;
}

static bool fake_verify(void *ctx, unsigned slot,
                        const ota_manifest_t *manifest)
{
    fake_flash_t *f = (fake_flash_t *)ctx;
    assert(slot == 1U);
    return boot_crc32(f->slot, manifest->image_size) ==
           manifest->image_crc32;
}

static bool fake_stage(void *ctx, unsigned slot,
                       const ota_manifest_t *manifest)
{
    fake_flash_t *f = (fake_flash_t *)ctx;
    (void)manifest;
    assert(slot == 1U);
    f->staged = true;
    return true;
}

static size_t build_frame(uint8_t *out, uint8_t type, uint16_t seq,
                          uint32_t offset, const uint8_t *payload,
                          uint16_t len)
{
    out[0] = 'O';
    out[1] = 'T';
    out[2] = type;
    out[3] = (uint8_t)seq;
    out[4] = (uint8_t)(seq >> 8);
    out[5] = (uint8_t)offset;
    out[6] = (uint8_t)(offset >> 8);
    out[7] = (uint8_t)(offset >> 16);
    out[8] = (uint8_t)(offset >> 24);
    out[9] = (uint8_t)len;
    out[10] = (uint8_t)(len >> 8);
    if (len > 0U) {
        memcpy(&out[OTA_FRAME_HEADER_SIZE], payload, len);
    }
    /* CRC как в приёмнике: заголовок без CRC, затем payload. */
    uint8_t joined[9U + OTA_CHUNK_MAX];
    memcpy(joined, &out[2], 9U);
    if (len > 0U) {
        memcpy(&joined[9], payload, len);
    }
    uint16_t crc = ota_crc16(joined, 9U + len);
    out[11] = (uint8_t)crc;
    out[12] = (uint8_t)(crc >> 8);
    return OTA_FRAME_HEADER_SIZE + len;
}

int main(void)
{
    uint8_t image[2500];
    for (size_t i = 0; i < sizeof(image); i++) {
        image[i] = (uint8_t)(i * 37U + 11U);
    }

    fake_flash_t flash;
    memset(&flash, 0, sizeof(flash));
    ota_ops_t ops = {&flash, fake_erase, fake_write, fake_verify,
                     fake_stage};
    ota_receiver_t rx;
    ota_receiver_init(&rx, &ops, 1U, 100U);

    uint8_t frame[OTA_FRAME_HEADER_SIZE + OTA_CHUNK_MAX];
    uint8_t manifest[12];
    uint32_t crc = boot_crc32(image, sizeof(image));
    memcpy(&manifest[0], &(uint32_t){sizeof(image)}, 4U);
    memcpy(&manifest[4], &crc, 4U);
    memcpy(&manifest[8], &(uint32_t){101U}, 4U);

    size_t n = build_frame(frame, OTA_MSG_MANIFEST, 0U, 0U, manifest, 12U);
    assert(ota_receiver_frame(&rx, frame, n) == OTA_OK);
    assert(flash.erased && rx.state == OTA_STATE_RECEIVING);

    /* Кусок не по порядку не ломает приём: ACK скажет next_offset. */
    n = build_frame(frame, OTA_MSG_DATA, 2U, 1024U, &image[1024], 1024U);
    assert(ota_receiver_frame(&rx, frame, n) == OTA_ERR_OFFSET);
    assert(rx.next_offset == 0U && rx.state == OTA_STATE_RECEIVING);

    /* Битый CRC кадра отклоняется до записи. */
    n = build_frame(frame, OTA_MSG_DATA, 1U, 0U, image, 1024U);
    frame[20] ^= 1U;
    assert(ota_receiver_frame(&rx, frame, n) == OTA_ERR_FRAME);
    assert(rx.next_offset == 0U);

    uint16_t seq = 1U;
    for (uint32_t offset = 0U; offset < sizeof(image);) {
        uint16_t len = (uint16_t)((sizeof(image) - offset > OTA_CHUNK_MAX)
                                      ? OTA_CHUNK_MAX
                                      : sizeof(image) - offset);
        n = build_frame(frame, OTA_MSG_DATA, seq, offset, &image[offset],
                        len);
        assert(ota_receiver_frame(&rx, frame, n) == OTA_OK);
        offset += len;
        seq++;
    }

    n = build_frame(frame, OTA_MSG_FINISH, seq, 0U, NULL, 0U);
    assert(ota_receiver_frame(&rx, frame, n) == OTA_OK);
    assert(rx.state == OTA_STATE_DONE && flash.staged);
    assert(memcmp(flash.slot, image, sizeof(image)) == 0);

    /* Старая версия отклоняется до стирания слота. */
    memset(&flash, 0, sizeof(flash));
    ota_receiver_init(&rx, &ops, 1U, 100U);
    memcpy(&manifest[8], &(uint32_t){99U}, 4U);
    n = build_frame(frame, OTA_MSG_MANIFEST, 0U, 0U, manifest, 12U);
    assert(ota_receiver_frame(&rx, frame, n) == OTA_ERR_VERSION);
    assert(!flash.erased);

    uint8_t ack[32];
    assert(ota_build_ack(ack, sizeof(ack), 7U, OTA_ERR_OFFSET, 1024U) ==
           OTA_FRAME_HEADER_SIZE + 5U);
    assert(ack[2] == OTA_MSG_ACK && ack[13] == OTA_ERR_OFFSET);

    puts("test_ota_receiver: OK");
    return 0;
}
