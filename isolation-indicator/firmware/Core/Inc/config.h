#ifndef CONFIG_H
#define CONFIG_H
/* Все пороги, коэффициенты и пины — только здесь.
 * Меняешь железо или пороги — правишь этот файл, а не код по всему проекту. */

/* --- Аналоговый вход ---
 * Делитель каждого канала: HV -> [3 x 330 кОм последовательно, высоковольтные] -> узел АЦП ->
 * 3.3 кОм -> опорные 1.65 В (середина питания, буфер на ОУ).
 * Смещение в середину нужно, потому что минус шины отрицателен к кузову,
 * а АЦП отрицательных напряжений не меряет.
 * U_hv = (U_adc - 1.65 В) * (R_top + R_bottom) / R_bottom, R_top=990 кОм, R_bottom=3.3 кОм => 301.
 * Калибровать по факту на стенде. */
#define CFG_DIVIDER_RATIO_X100   30100   /* 301.00 */
#define CFG_MIDREF_MV            1650
#define CFG_ADC_VREF_MV          3300
#define CFG_ADC_FULL_SCALE       4095

/* Сопротивление делителя к кузову, кОм. Порядок важен: оно сравнимо с порогами
 * изоляции (0.5-10 МОм), иначе сдвиг либо не виден, либо сразу уходит в пробой.
 * Ток делителя при 400 В: ~0.4 мА. */
#define CFG_DIVIDER_TO_CHASSIS_KOHM 990

/* --- Пороги состояний по |D|, где D = (U+ + U-) / (U+ - U-), в промилле ---
 * D=0: кузов ровно посередине. |D| растёт при утечке с одной стороны. */
#define CFG_D_EXCELLENT_PERMILLE 50    /* <5%  отлично, как новая */
#define CFG_D_GOOD_PERMILLE      150   /* <15% хорошо */
#define CFG_D_MARGINAL_PERMILLE  350   /* <35% удовлетворительно, на грани; выше — пробой */
#define CFG_D_HYSTERESIS_PERMILLE 20   /* гистерезис 2%, чтобы шкала не дёргалась на границе */

/* Ниже этого напряжения шин считаем: контакторы разомкнуты, мерить нечего. */
#define CFG_MIN_BUS_VOLTAGE_V    50
/* Выше этого — авария входа (обрыв нижнего резистора, пробой делителя). */
#define CFG_MAX_BUS_VOLTAGE_V    1000

/* --- Периоды, мс --- */
#define CFG_SAMPLE_PERIOD_MS     10
#define CFG_EVAL_PERIOD_MS       100
#define CFG_UART_PERIOD_MS       1000
#define CFG_AVG_SAMPLES          32    /* усреднение АЦП, окно ~320 мс */

/* --- Пины (STM32G031K8T6, LQFP32) ---
 * PA0 = ADC IN0  канал U+ ; PA1 = ADC IN1 канал U- ; PA3 = ADC IN3 контроль опоры 1.65 В
 * PA2 = USART2 TX к логгеру (AF1)
 * PB0..PB4 = светодиоды шкалы, PB5 = пищалка через транзистор */
#define CFG_LED_PORT_BASE  0x50000400UL /* GPIOB */
#define CFG_LED_EXCELLENT  0
#define CFG_LED_GOOD       1
#define CFG_LED_MARGINAL   2
#define CFG_LED_NO_MEASURE 3
#define CFG_LED_BREAKDOWN  4
#define CFG_BUZZER_PIN     5

#define CFG_UART_BAUD      115200
#define CFG_FIRMWARE_VERSION "1.0"
#endif
