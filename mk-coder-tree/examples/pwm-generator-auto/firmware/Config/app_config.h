/* Конфигурация из цифр ТЗ. Менять только через ТЗ дерева. */
#ifndef APP_CONFIG_H
#define APP_CONFIG_H

/* Частота PWM минимум?, Гц */
#define CFG_PWM_FREQ_MIN_HZ (1)
/* Частота PWM максимум?, Гц */
#define CFG_PWM_FREQ_MAX_HZ (20000)
/* Шаг скважности?, % */
#define CFG_PWM_STEP_PERCENT (1)
/* Каналов PWM?, шт */
#define CFG_PWM_CHANNELS (2)
/* Ток выхода максимум?, А */
#define CFG_OUTPUT_CURRENT_A (3)
/* Антидребезг входа разрешения?, мс */
#define CFG_DEBOUNCE_MS (20)
/* Температура среды минимум?, °C */
#define CFG_ENV_TEMP_MIN_C (-20)
/* Температура среды максимум?, °C */
#define CFG_ENV_TEMP_MAX_C (60)
/* Питание минимум?, В */
#define CFG_SUPPLY_MIN_V (9)
/* Питание максимум?, В */
#define CFG_SUPPLY_MAX_V (16)
/* Ток логики максимум?, мА */
#define CFG_LOGIC_CURRENT_MA (100)
/* Отключение аварии за?, мс */
#define CFG_FAULT_TIME_MS (100)
/* Период управления?, мс */
#define CFG_CONTROL_PERIOD_MS (10)
/* Подтверждение включения удержанием?, мс */
#define CFG_CONFIRM_MS (1000)
/* Объём настроек?, байт */
#define CFG_SETTINGS_BYTES (64)
/* Аварию на стенде доказать отключением за?, мс */
#define CFG_ACCEPT_FAULT_MS (100)

#endif
