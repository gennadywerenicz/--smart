/* Конфигурация из цифр ТЗ. Менять только через ТЗ дерева. */
#ifndef APP_CONFIG_H
#define APP_CONFIG_H

/* Скорость CAN?, бод */
#define CFG_CAN_BAUD (500000)
/* Сколько ID принимаем?, шт */
#define CFG_CAN_IDS (20)
/* Период записи?, мс */
#define CFG_LOG_PERIOD_MS (100)
/* Глубина журнала?, сут */
#define CFG_LOG_DAYS (30)
/* Температура среды минимум?, °C */
#define CFG_ENV_TEMP_MIN_C (-20)
/* Температура среды максимум?, °C */
#define CFG_ENV_TEMP_MAX_C (60)
/* Питание минимум?, В */
#define CFG_SUPPLY_MIN_V (9)
/* Питание максимум?, В */
#define CFG_SUPPLY_MAX_V (16)
/* Ток логики максимум?, мА */
#define CFG_LOGIC_CURRENT_MA (150)
/* Отключение аварии за?, мс */
#define CFG_FAULT_TIME_MS (1000)
/* Период управления?, мс */
#define CFG_CONTROL_PERIOD_MS (100)
/* Скорость UART?, бод */
#define CFG_UART_BAUD (115200)
/* Потеря связи дольше — безопасное состояние?, мс */
#define CFG_LINK_TIMEOUT_MS (5000)
/* Записей хранить?, шт */
#define CFG_LOG_RECORDS (100000)
/* Аварию на стенде доказать отключением за?, мс */
#define CFG_ACCEPT_FAULT_MS (1000)

#endif
