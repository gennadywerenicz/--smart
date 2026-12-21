/* Ядро G474: разбор протокола, лимиты, watchdog луча.
 * Чистый C без регистров: тестируется на хосте, в прошивку
 * вставляется рядом с TIM PWM серво и USART из проекта
 * smart-headlight (firmware/g474). Луч по умолчанию ВЫКЛ.
 */
#ifndef SERVO_CORE_H
#define SERVO_CORE_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float x_deg;
    float y_deg;
    bool beam_on;
    uint32_t last_valid_ms;
    bool have_cmd;
} servo_core_t;

void servo_core_init(servo_core_t *s);
/* Разобрать строку "$LH,seq,x100,y100,beam*CRC\n". true если принята. */
bool servo_core_parse(servo_core_t *s, const char *line, uint32_t now_ms);
/* Вызывать периодически: молчание >300 мс -> луч выкл, цель в центр. */
void servo_core_tick(servo_core_t *s, uint32_t now_ms);

#endif
