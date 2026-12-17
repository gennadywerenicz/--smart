#include "vision_blob.h"

#include <string.h>

/* Union-find одним проходом по сетке с шагом 1. Для учебного кадра
 * 160x120 статический буфер меток; для большего кадра размер задаётся
 * здесь и проверяется, а не выделяется malloc в цикле. */
#define BLOB_MAX_W 320
#define BLOB_MAX_H 240
#define BLOB_MAX_LABELS 512

static int16_t s_parent[BLOB_MAX_LABELS];
static uint32_t s_area[BLOB_MAX_LABELS];
static uint32_t s_sum_x[BLOB_MAX_LABELS];
static uint32_t s_sum_y[BLOB_MAX_LABELS];

static int find_root(int a)
{
    while (s_parent[a] != a) {
        s_parent[a] = s_parent[s_parent[a]];
        a = s_parent[a];
    }
    return a;
}

static void unite(int a, int b)
{
    a = find_root(a);
    b = find_root(b);
    if (a != b) {
        s_parent[b] = (int16_t)a;
    }
}

void blob_tracker_init(blob_tracker_t *t, uint8_t threshold,
                       uint32_t min_area_px, float gate_px)
{
    memset(t, 0, sizeof(*t));
    t->threshold = threshold;
    t->min_area_px = min_area_px;
    t->gate_px = gate_px;
}

blob_result_t blob_tracker_process(blob_tracker_t *t, const uint8_t *frame,
                                   int w, int h)
{
    blob_result_t res = {0};
    if (t == NULL || frame == NULL || w <= 0 || h <= 0 ||
        w > BLOB_MAX_W || h > BLOB_MAX_H) {
        return res;
    }

    /* Метки только предыдущей строки нужны для связности, но для
     * простоты и честности учебного кода держим полную карту меток
     * статически на максимальный кадр. */
    static int16_t labels[BLOB_MAX_W * BLOB_MAX_H];
    int n_labels = 0;

    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            int idx = y * w + x;
            if (frame[idx] >= t->threshold) {
                labels[idx] = -1;
                continue;
            }
            int left = (x > 0) ? labels[idx - 1] : -1;
            int up = (y > 0) ? labels[idx - w] : -1;
            if (left < 0 && up < 0) {
                if (n_labels >= BLOB_MAX_LABELS) {
                    labels[idx] = -1;
                    continue;
                }
                labels[idx] = (int16_t)n_labels;
                s_parent[n_labels] = (int16_t)n_labels;
                s_area[n_labels] = 0;
                s_sum_x[n_labels] = 0;
                s_sum_y[n_labels] = 0;
                n_labels++;
            } else if (left >= 0 && up >= 0) {
                labels[idx] = (int16_t)left;
                unite(left, up);
            } else {
                labels[idx] = (int16_t)(left >= 0 ? left : up);
            }
        }
    }

    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            int lab = labels[y * w + x];
            if (lab < 0) {
                continue;
            }
            int root = find_root(lab);
            s_area[root]++;
            s_sum_x[root] += (uint32_t)x;
            s_sum_y[root] += (uint32_t)y;
        }
    }

    int best = -1;
    float best_score = 0.0f;
    for (int i = 0; i < n_labels; i++) {
        if (find_root(i) != i || s_area[i] < t->min_area_px) {
            continue;
        }
        float cx = (float)s_sum_x[i] / (float)s_area[i];
        float cy = (float)s_sum_y[i] / (float)s_area[i];
        float score = (float)s_area[i];
        if (t->have_last && t->gate_px > 0.0f) {
            float dx = cx - t->last_cx_px;
            float dy = cy - t->last_cy_px;
            if (dx * dx + dy * dy > t->gate_px * t->gate_px) {
                continue; /* чужое пятно вне ворот не перехватывает цель */
            }
            score -= (dx * dx + dy * dy) * 0.01f;
        }
        if (best < 0 || score > best_score) {
            best = i;
            best_score = score;
        }
    }

    if (best < 0) {
        return res;
    }
    res.found = true;
    res.area_px = s_area[best];
    res.cx_px = (float)s_sum_x[best] / (float)s_area[best];
    res.cy_px = (float)s_sum_y[best] / (float)s_area[best];
    t->last_cx_px = res.cx_px;
    t->last_cy_px = res.cy_px;
    t->have_last = true;
    return res;
}
