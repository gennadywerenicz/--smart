/* blob_tracker.c - порог по цвету, связные компоненты, выбор цели.
 *
 * Почему компоненты, а не центроид всех "красных" пикселей кадра:
 * два пятна и шум одним центроидом сливаются в точку между объектами,
 * где ничего нет. Компонента - связное пятно; выбираем одну по площади
 * и близости к предсказанному центру (ворота), остальные игнорируем.
 *
 * Алгоритм: один проход по прореженной сетке, метки соседей слева и
 * сверху, union-find для слияний. Статистика компоненты копится по корню
 * метки; при слиянии двух корней статистика меньшего переливается в
 * больший. Второй проход по кадру не нужен.
 */
#include "blob_tracker.h"

#include <string.h>

#define MAX_LABELS 256

static uint16_t s_labels[TRACKER_MAX_GRID_W * TRACKER_MAX_GRID_H];
static uint16_t s_parent[MAX_LABELS];

typedef struct {
    uint32_t sum_x, sum_y; /* суммы координат сетки */
    uint16_t area;
    uint16_t x0, y0, x1, y1;
    bool used;
} CompStats;

static CompStats s_stats[MAX_LABELS];

static uint16_t find_root(uint16_t a)
{
    while (s_parent[a] != a) {
        s_parent[a] = s_parent[s_parent[a]]; /* сжатие пути */
        a = s_parent[a];
    }
    return a;
}

static void merge_into(uint16_t dst, uint16_t src)
{
    CompStats *d = &s_stats[dst];
    CompStats *s = &s_stats[src];
    d->sum_x += s->sum_x;
    d->sum_y += s->sum_y;
    d->area = (uint16_t)(d->area + s->area);
    if (s->x0 < d->x0) d->x0 = s->x0;
    if (s->y0 < d->y0) d->y0 = s->y0;
    if (s->x1 > d->x1) d->x1 = s->x1;
    if (s->y1 > d->y1) d->y1 = s->y1;
    s->used = false;
    s_parent[src] = dst;
}

static bool is_target_pixel(uint16_t px, const TrackerConfig *cfg)
{
    /* RGB565: RRRRR GGGGGG BBBBB. Приведение к 0..255 сдвигом грубое
     * (31<<3 = 248, не 255), для порога с запасом этого хватает; точное
     * расширение - повтор старших бит: (r<<3)|(r>>2). */
    uint8_t r = (uint8_t)(((px >> 11) & 0x1Fu) << 3);
    uint8_t g = (uint8_t)(((px >> 5) & 0x3Fu) << 2);
    uint8_t b = (uint8_t)((px & 0x1Fu) << 3);
    return r > cfg->r_min &&
           (int)r > (int)g + cfg->margin &&
           (int)r > (int)b + cfg->margin;
}

void tracker_init(BlobTracker *t, const TrackerConfig *cfg)
{
    memset(t, 0, sizeof(*t));
    t->cfg = *cfg;
    t->state = TRACKER_NO_TARGET;
}

float ema_update(float y, float x, float alpha)
{
    return y + alpha * (x - y);
}

bool tracker_process(BlobTracker *t, const uint16_t *frame,
                     uint16_t width, uint16_t height, TrackResult *out)
{
    if (t == NULL || frame == NULL || out == NULL || width == 0 || height == 0)
        return false;
    uint8_t step = t->cfg.step ? t->cfg.step : 1;
    uint16_t gw = (uint16_t)((width + step - 1) / step);
    uint16_t gh = (uint16_t)((height + step - 1) / step);
    if (gw > TRACKER_MAX_GRID_W || gh > TRACKER_MAX_GRID_H)
        return false;

    memset(s_labels, 0, (size_t)gw * gh * sizeof(s_labels[0]));
    memset(s_stats, 0, sizeof(s_stats));
    uint16_t next_label = 1; /* 0 = фон */

    for (uint16_t gy = 0; gy < gh; gy++) {
        for (uint16_t gx = 0; gx < gw; gx++) {
            uint16_t x = (uint16_t)(gx * step);
            uint16_t y = (uint16_t)(gy * step);
            /* Индекс в пикселях, не в байтах: буфер uint16_t[width*height].
             * Исходная ошибка "FRAME_SIZE = W*H байт при RGB565" давала
             * выход за буфер в два раза. */
            if (!is_target_pixel(frame[(size_t)y * width + x], &t->cfg))
                continue;

            uint16_t left = gx ? s_labels[(size_t)gy * gw + gx - 1] : 0;
            uint16_t up = gy ? s_labels[(size_t)(gy - 1) * gw + gx] : 0;
            uint16_t label;
            if (left == 0 && up == 0) {
                if (next_label >= MAX_LABELS)
                    continue; /* слишком много пятен: лишние игнорируем */
                label = next_label++;
                s_parent[label] = label;
                s_stats[label].used = true;
                s_stats[label].x0 = s_stats[label].x1 = gx;
                s_stats[label].y0 = s_stats[label].y1 = gy;
            } else if (left != 0 && up != 0 && find_root(left) != find_root(up)) {
                label = find_root(left);
                merge_into(label, find_root(up));
            } else {
                label = find_root(left ? left : up);
            }
            s_labels[(size_t)gy * gw + gx] = label;
            CompStats *s = &s_stats[label];
            s->sum_x += gx;
            s->sum_y += gy;
            s->area++;
            if (gx < s->x0) s->x0 = gx;
            if (gy < s->y0) s->y0 = gy;
            if (gx > s->x1) s->x1 = gx;
            if (gy > s->y1) s->y1 = gy;
        }
    }

    /* Выбор компоненты. В трекинге ворота вокруг прошлого центра важнее
     * площади: чужое большое пятно сбоку не должно уводить трек. */
    bool tracking = (t->state == TRACKER_TRACKING || t->state == TRACKER_ACQUIRING);
    uint16_t min_area = tracking ? t->cfg.min_area_keep : t->cfg.min_area_acquire;
    int best = -1;
    float best_score = 0.0f;
    for (uint16_t i = 1; i < next_label; i++) {
        if (!s_stats[i].used || s_stats[i].area < min_area)
            continue;
        if (t->cfg.max_area && s_stats[i].area > t->cfg.max_area)
            continue;
        float cx = (float)s_stats[i].sum_x / (float)s_stats[i].area * step;
        float cy = (float)s_stats[i].sum_y / (float)s_stats[i].area * step;
        float score = (float)s_stats[i].area;
        if (t->have_last && t->cfg.gate_radius_px) {
            float dx = cx - t->last_cx;
            float dy = cy - t->last_cy;
            float dist2 = dx * dx + dy * dy;
            float gate = (float)t->cfg.gate_radius_px;
            if (tracking && dist2 > gate * gate)
                continue; /* вне ворот в трекинге не берём */
            score /= 1.0f + dist2 / (gate * gate); /* ближе - лучше */
        }
        if (best < 0 || score > best_score) {
            best = (int)i;
            best_score = score;
        }
    }

    memset(out, 0, sizeof(*out));
    if (best >= 0) {
        CompStats *s = &s_stats[best];
        out->found = true;
        out->cx = (float)s->sum_x / (float)s->area * step;
        out->cy = (float)s->sum_y / (float)s->area * step;
        out->area_grid = s->area;
        out->area_px_est = (uint32_t)s->area * step * step;
        out->bbox_x0 = (uint16_t)(s->x0 * step);
        out->bbox_y0 = (uint16_t)(s->y0 * step);
        out->bbox_x1 = (uint16_t)(s->x1 * step);
        out->bbox_y1 = (uint16_t)(s->y1 * step);
        t->last_cx = out->cx;
        t->last_cy = out->cy;
        t->have_last = true;
        t->miss_count = 0;
        if (t->state == TRACKER_TRACKING) {
            /* остаёмся */
        } else if (++t->hit_streak >= (t->cfg.acquire_frames ? t->cfg.acquire_frames : 1)) {
            t->state = TRACKER_TRACKING;
        } else {
            t->state = TRACKER_ACQUIRING;
        }
    } else {
        out->found = false;
        t->hit_streak = 0;
        if (t->state == TRACKER_TRACKING || t->state == TRACKER_ACQUIRING) {
            if (++t->miss_count >= (t->cfg.lost_frames ? t->cfg.lost_frames : 1)) {
                t->state = TRACKER_LOST;
                t->have_last = false;
                t->miss_count = 0;
            }
        } else if (t->state == TRACKER_LOST) {
            t->state = TRACKER_NO_TARGET;
        }
    }
    out->state = t->state;
    out->miss_count = t->miss_count;
    return true;
}
