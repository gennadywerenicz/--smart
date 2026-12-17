#pragma once

#include <stdbool.h>
#include <stdint.h>

/* Поиск тёмного пятна без ИИ: порог, связные компоненты, выбор по
 * площади и воротам вокруг прошлого центра. Дистанцию по площади
 * не обещаем: без калибровки объекта и оптики это выдумка. */

typedef struct {
    bool found;
    float cx_px;
    float cy_px;
    uint32_t area_px;
} blob_result_t;

typedef struct {
    uint8_t threshold;      /* пиксель темнее порога считается пятном */
    uint32_t min_area_px;
    float gate_px;          /* радиус ворот вокруг прошлого центра, 0 = без ворот */
    float last_cx_px;
    float last_cy_px;
    bool have_last;
} blob_tracker_t;

void blob_tracker_init(blob_tracker_t *t, uint8_t threshold,
                       uint32_t min_area_px, float gate_px);
/* frame: grayscale, w*h байт, шаг строки = w. */
blob_result_t blob_tracker_process(blob_tracker_t *t, const uint8_t *frame,
                                   int w, int h);
