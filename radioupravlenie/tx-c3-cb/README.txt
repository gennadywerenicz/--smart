tx-c3-cb: передатчик перед CB-мостом, роль RC_ROLE_TX + профиль CB
(телеметрия считается свежей 15 с: через CB она редкая), цель esp32c3.
Сборка: . $IDF_PATH/export.sh && idf.py set-target esp32c3 && idf.py build
Прошивка: idf.py -p PORT flash monitor
Настройки: ../../common/rc_config.h, документация: ../../docs/07-cb-bridge.md
