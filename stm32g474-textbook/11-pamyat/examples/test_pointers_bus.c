#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "g474_bus_map.h"
#include "pointers_structs.h"

static void test_struct_layout_and_first_member(void)
{
    struct wagon wagons[3];

    memset(wagons, 0, sizeof(wagons));

    /* Адрес структуры численно равен адресу первого члена,
     * но типы указателей и шаг арифметики разные. */
    assert((void *)&wagons[0] == (void *)&wagons[0].data);
    assert((void *)&wagons[0] == (void *)&wagons[0].data[0]);
    assert(offsetof(struct wagon, data) == 0u);
    assert(offsetof(struct wagon, seq) >= 250u);
    assert(offsetof(struct wagon, next) >
           offsetof(struct wagon, seq));
    assert(sizeof(struct wagon) >=
           offsetof(struct wagon, next) + sizeof(struct wagon *));

    /* В массиве шаг равен sizeof(element), включая хвостовой padding. */
    assert((uint8_t *)&wagons[1] - (uint8_t *)&wagons[0] ==
           (ptrdiff_t)sizeof(struct wagon));
    assert((uint8_t *)(&wagons[0].data + 1) -
           (uint8_t *)&wagons[0].data == 250);
}

static void test_linked_list(void)
{
    struct wagon a;
    struct wagon b;
    struct wagon c;

    memset(&a, 0, sizeof(a));
    memset(&b, 0, sizeof(b));
    memset(&c, 0, sizeof(c));
    a.seq = 10u;
    b.seq = 20u;
    c.seq = 30u;
    a.next = &b;
    b.next = &c;

    assert(wagon_count_limited(&a, 10u) == 3u);
    assert(wagon_find_limited(&a, 20u, 10u) == &b);
    assert(wagon_find_limited(&a, 99u, 10u) == NULL);

    /* Цикл не должен вешать обход: limit ограничивает работу. */
    c.next = &a;
    assert(wagon_count_limited(&a, 7u) == 7u);
    assert(wagon_find_limited(&a, 99u, 7u) == NULL);
}

static void test_g474_address_map(void)
{
    assert(g474_classify_address(0x08000000u) == G474_REGION_FLASH);
    assert(g474_classify_address(0x10000000u) == G474_REGION_CCM_BASE);
    assert(g474_classify_address(0x20000000u) == G474_REGION_SRAM1);
    assert(g474_classify_address(0x20014000u) == G474_REGION_SRAM2);
    assert(g474_classify_address(0x20018000u) == G474_REGION_CCM_ALIAS);
    assert(g474_classify_address(0x40004400u) == G474_REGION_APB1);
    assert(g474_classify_address(0x40012C00u) == G474_REGION_APB2);
    assert(g474_classify_address(0x40021000u) == G474_REGION_AHB1);
    assert(g474_classify_address(0x48000000u) ==
           G474_REGION_AHB2_GPIO);
    assert(g474_classify_address(0x50000000u) ==
           G474_REGION_AHB2_ANALOG);
    assert(g474_classify_address(0xE000E010u) == G474_REGION_PPB);

    /* Ключевой нюанс CCM: DMA через alias, не через базовый адрес. */
    assert(!g474_dma_address_plausible(0x10000000u));
    assert(g474_dma_address_plausible(0x20018000u));
    assert(g474_dma_address_plausible(0x20000000u));
    assert(!g474_dma_address_plausible(0x08000000u));
}

int main(void)
{
    test_struct_layout_and_first_member();
    test_linked_list();
    test_g474_address_map();
    return 0;
}
