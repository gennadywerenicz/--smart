/* blob_tracker.h - трекинг цветного пятна без ИИ, чистый C11.
 *
 * Вход: кадр RGB565 (uint16_t на пиксель), ширина/высота в пикселях.
 * Выход: центроид выбранной связной компоненты, площадь, рамка, состояние.
 *
 * Это не драйвер камеры: кадр сюда приносит код захвата (FIFO, SPI-камера
 * или тест). Здесь только обработка, поэтому модуль проверяется на хосте
 * синтетическими кадрами (test_blob_tracker.c).
 */
#ifndef BLOB_TRACKER_H
#define BLOB_TRACKER_H

#include <stdbool.h>
#include <stdint.h>

/* Сетка после прореживания шагом step. Для кадра 160x120 и step=2 сетка
 * 80x60. Лимиты задают размер статических буферов меток: 128*96*2 = 24 КБ.
 * Уменьшайте под свой кадр, если RAM жалко. */
#define TRACKER_MAX_GRID_W 128
#define TRACKER_MAX_GRID_H 96

typedef struct {
    /* Порог цвета на приведённых к 0..255 каналах. Красное пятно:
     * r > r_min И r > g + margin И r > b + margin. Относительное условие
     * (margin) устойчивее к яркости, чем абсолютные g < const: при
     * затемнении все каналы падают вместе. */
    uint8_t r_min;
    uint8_t margin;
    /* Шаг прореживания: 1, 2, 4... Обрабатывается каждый step-й пиксель
     * по обеим осям, площадь в отсчётах сетки, не в пикселях кадра. */
    uint8_t step;
    /* Площадь компоненты в отсчётах сетки. acquire > keep: гистерезис,
     * захват строже удержания, иначе трек дёргается на границе порога. */
    uint16_t min_area_acquire;
    uint16_t min_area_keep;
    uint16_t max_area; /* 0 = без верхнего предела */
    /* Сколько кадров подряд нужно для захвата и сколько пропусков
     * терпеть до потери. */
    uint8_t acquire_frames;
    uint8_t lost_frames;
    /* Радиус ворот вокруг предсказанного центра, пиксели кадра.
     * 0 = ворота выключены, выбирается самая большая компонента. */
    uint16_t gate_radius_px;
} TrackerConfig;

typedef enum {
    TRACKER_NO_TARGET = 0, /* цели нет, ищем по всему кадру */
    TRACKER_ACQUIRING,     /* кандидат есть, ждём подтверждения кадрами */
    TRACKER_TRACKING,      /* цель захвачена */
    TRACKER_LOST           /* цель была и пропала: один кадр этого состояния,
                              дальше NO_TARGET; привод решает сам, что делать */
} TrackerState;

typedef struct {
    TrackerState state;
    bool found;          /* компонента принята в этом кадре */
    float cx, cy;        /* центроид, пиксели исходного кадра */
    uint16_t area_grid;  /* площадь в отсчётах сетки */
    uint32_t area_px_est;/* оценка площади в пикселях: area_grid * step^2 */
    uint16_t bbox_x0, bbox_y0, bbox_x1, bbox_y1; /* рамка, пиксели кадра */
    uint8_t miss_count;
} TrackResult;

typedef struct {
    TrackerConfig cfg;
    TrackerState state;
    float last_cx, last_cy; /* последний принятый центр: ворота и прогноз */
    bool have_last;
    uint8_t hit_streak;
    uint8_t miss_count;
} BlobTracker;

void tracker_init(BlobTracker *t, const TrackerConfig *cfg);

/* Обработать один кадр. frame: width*height пикселей RGB565, строка за
 * строкой без выравнивания. Возвращает false при плохих аргументах или
 * сетке больше лимита; результат при этом не трогается. */
bool tracker_process(BlobTracker *t, const uint16_t *frame,
                     uint16_t width, uint16_t height, TrackResult *out);

/* Экспоненциальное сглаживание: y += alpha * (x - y), alpha в (0,1].
 * Это НЕ фильтр Калмана: нет модели скорости и ковариации, есть только
 * компромисс шум/запаздывание. Запаздывание на рампе примерно
 * (1-alpha)/alpha кадров. Нужна скорость и предсказание на задержку -
 * берите Калмана из модуля 08. */
float ema_update(float y, float x, float alpha);

#endif /* BLOB_TRACKER_H */
