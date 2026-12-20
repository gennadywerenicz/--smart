#include "boot_proto.h"
#include "settings_record.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void put_u16(uint8_t *p, uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
static void put_u32(uint8_t *p, uint32_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);p[2]=(uint8_t)(v>>16);p[3]=(uint8_t)(v>>24);}

int main(void)
{
    settings_t s = {0xFFFFFFFEu, 620, 8000, 500, 1000};
    settings_t out;
    uint8_t a[SETTINGS_RECORD_SIZE], b[SETTINGS_RECORD_SIZE];
    assert(settings_encode(&s, a));
    assert(settings_decode(a, &out));
    assert(out.generation == s.generation && out.setpoint_x10 == 620);
    a[12] ^= 1u; /* битый байт ловит CRC */
    assert(!settings_decode(a, &out));

    s.generation = 0xFFFFFFFEu; assert(settings_encode(&s, a));
    s.generation = 1u;          assert(settings_encode(&s, b));
    assert(settings_select_newest(a, b, &out) == 1 && out.generation == 1u);
    s.setpoint_x10 = 900;       assert(!settings_encode(&s, b));
    s.setpoint_x10 = 550; s.kp_x1000 = -1; assert(!settings_validate(&s));

    uint8_t image[600];
    for (size_t i = 0; i < sizeof(image); i++) image[i] = (uint8_t)(i * 37u);
    uint8_t man[BOOT_MANIFEST_SIZE];
    memcpy(man, "TZ8U", 4);
    put_u32(man + 4, sizeof(image));
    put_u32(man + 8, boot_crc32(image, sizeof(image)));
    put_u32(man + 12, 7);
    boot_manifest_t m;
    assert(boot_manifest_decode(man, 1024, 7, &m));
    assert(!boot_manifest_decode(man, 512, 1, &m)); /* не влезает */
    assert(!boot_manifest_decode(man, 1024, 8, &m)); /* антиоткат */

    boot_rx_t rx;
    assert(boot_rx_begin(&rx, &m));
    uint16_t seq = 0;
    uint32_t offset = 0;
    while (offset < sizeof(image)) {
        uint16_t plen = (uint16_t)((sizeof(image) - offset > 256)
                                       ? 256 : sizeof(image) - offset);
        uint8_t frame[BOOT_PACKET_MAX_SIZE];
        frame[0] = 'D';
        put_u16(frame + 1, seq);
        put_u32(frame + 3, offset);
        put_u16(frame + 7, plen);
        memcpy(frame + 9, image + offset, plen);
        put_u16(frame + 9 + plen, boot_crc16(frame, 9 + plen));
        const uint8_t *payload = NULL;
        uint16_t got_len = 0, got_seq = 0;
        assert(boot_rx_check_packet(&rx, frame, 9u + plen + 2u,
                                    &payload, &got_len, &got_seq) ==
               BOOT_PKT_ACCEPT);
        assert(got_len == plen && got_seq == seq);
        assert(boot_rx_commit(&rx, payload, got_len));
        /* Повтор после потери ACK не пишется второй раз. */
        assert(boot_rx_check_packet(&rx, frame, 9u + plen + 2u,
                                    NULL, NULL, NULL) == BOOT_PKT_DUPLICATE);
        offset += plen;
        seq++;
    }
    uint8_t fin[BOOT_FINISH_SIZE];
    fin[0] = 'E';
    put_u32(fin + 1, sizeof(image));
    put_u32(fin + 5, boot_crc32(image, sizeof(image)));
    put_u16(fin + 9, boot_crc16(fin, 9));
    assert(boot_rx_finish_ok(&rx, fin, sizeof(fin)));
    fin[1] ^= 1u;
    assert(!boot_rx_finish_ok(&rx, fin, sizeof(fin)));

    uint8_t resp[BOOT_RESPONSE_SIZE];
    boot_make_response(true, 3, 519, resp);
    assert(resp[0] == BOOT_ACK && resp[1] == 3 && resp[3] == 0x07);
    printf("tz8 tests OK\n");
    return 0;
}
