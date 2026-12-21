relay-c3: роль RC_ROLE_RELAY, LoRa=выкл, цель esp32c3.
Сборка: . $IDF_PATH/export.sh && idf.py set-target esp32c3 && idf.py build
Прошивка: idf.py -p PORT flash monitor
Настройки: ../../common/rc_config.h, документация: ../../README.md
