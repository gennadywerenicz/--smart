rx-s3: роль RC_ROLE_RX, LoRa=выкл, цель esp32s3.
Сборка: . $IDF_PATH/export.sh && idf.py set-target esp32s3 && idf.py build
Прошивка: idf.py -p PORT flash monitor
Настройки: ../../common/rc_config.h, документация: ../../README.md
