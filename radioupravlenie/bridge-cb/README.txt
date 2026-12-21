bridge-cb: роль RC_ROLE_BRIDGE_CB, мост ESP-NOW <-> CB 27 МГц, цель esp32c3.
Нужно ДВА таких узла: один у передатчика, второй у приёмника, у каждого
своя заводская CB-станция. Подключение и настройка: ../../docs/07-cb-bridge.md
Сборка: . $IDF_PATH/export.sh && idf.py set-target esp32c3 && idf.py build
Прошивка: idf.py -p PORT flash monitor
Настройки: ../../common/rc_config.h, документация: ../../README.md
