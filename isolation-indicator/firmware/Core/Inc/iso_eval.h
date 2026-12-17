#ifndef ISO_EVAL_H
#define ISO_EVAL_H
#include <stdint.h>
#include <stdbool.h>

/* Чистая логика оценки изоляции методом потенциала. Без железа:
 * этот файл можно тестировать на компьютере. */

typedef enum {
    ISO_EXCELLENT = 0,  /* отлично, как новая */
    ISO_GOOD,           /* хорошо */
    ISO_MARGINAL,       /* удовлетворительно, но на грани */
    ISO_NO_MEASURE,     /* не меряется: нет напряжения шин или канал мёртв */
    ISO_BREAKDOWN       /* пробой */
} iso_state_t;

typedef struct {
    iso_state_t state;
    int32_t  u_plus_mv;     /* плюс шины к кузову, мВ (знак +) */
    int32_t  u_minus_mv;    /* минус шины к кузову, мВ (знак -) */
    int32_t  bus_mv;        /* U+ - U- */
    int32_t  shift_permille;/* D*1000 со знаком: + утечка со стороны плюса */
    uint32_t r_iso_kohm;    /* оценка сопротивления изоляции, кОм; 0 = не оценено */
    bool     channel_fault; /* обрыв/насыщение канала */
} iso_result_t;

/* prev_state нужен для гистерезиса. adc_ok=false при сбое самопроверки АЦП. */
iso_result_t iso_evaluate(int32_t u_plus_mv, int32_t u_minus_mv,
                          bool adc_ok, iso_state_t prev_state);
const char *iso_state_name(iso_state_t s); /* короткое имя для протокола */
#endif
