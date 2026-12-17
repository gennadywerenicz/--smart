#ifndef CONTROL_H
#define CONTROL_H

#include <stdbool.h>
#include <stdint.h>

/* Контур слежения: Калман по центроиду пятна + P-регулятор по пеленгу.
 *
 * Почему Калман, а не EMA: EMA только сглаживает и запаздывает на
 * (1-alpha)/alpha кадров. Здесь задержка захвата и серво сравнима с
 * периодом кадра, поэтому нужна скорость пятна и предсказание, где
 * пятно будет, когда голова доедет. Калман даёт и то и другое.
 * Почему без интеграла: постоянный перекос - это калибровка центра
 * кадра и механики, а не ошибка контура; интеграл при потере цели
 * накапливается и потом дёргает голову.
 *
 * Чистый C без регистров: проверяется хост-тестами (tests/test_control.c).
 */

typedef struct {
    float pos;      /* позиция центроида, пиксели */
    float vel;      /* скорость, пиксели/сек */
    float p00, p01, p11; /* ковариация (симметричная 2x2) */
    bool init;
} KalmanAxis;

typedef struct {
    KalmanAxis x, y;
    int32_t pan_mdeg, tilt_mdeg; /* текущая цель серво от центра */
    uint32_t last_seen_ms;
    bool have_target;
} TrackControl;

void control_init(TrackControl *c);

/* Один кадр с найденной целью. cx, cy - центроид в пикселях кадра
 * cam_w x cam_h, now_ms - метка времени кадра, dt_s - период кадра.
 * Возвращает true, если цель принята и углы обновлены. */
bool control_update(TrackControl *c, float cx, float cy,
                    uint16_t cam_w, uint16_t cam_h,
                    float fov_x_deg, float dt_s, uint32_t now_ms);

/* Кадр без цели или нет кадра: держать позицию, после LOST_HOLD_MS
 * плавно возвращаться в центр. Вызывать периодически. */
void control_no_target(TrackControl *c, uint32_t now_ms);

#endif
