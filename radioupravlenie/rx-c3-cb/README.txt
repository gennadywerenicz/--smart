rx-c3-cb: приёмник за CB-мостом, роль RC_ROLE_RX + профиль failsafe CB
(HOLD ~10 с вместо 250 мс: кадры через CB редкие), цель esp32c3.
Сборка: . $IDF_PATH/export.sh && idf.py set-target esp32c3 && idf.py build
Прошивка: idf.py -p PORT flash monitor
Настройки: ../../common/rc_config.h, документация: ../../docs/07-cb-bridge.md
