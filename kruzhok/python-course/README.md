# Курс Python: связка ПК и МК — рабочие примеры

Программа курса: ../KURS-PYTHON.md (копия в этой папке после публикации).
Примеры: examples/ (Python), firmware/ (C-сниппеты G474),
esp32-gateway/ (шлюз UART→MQTT, config.example.h скопировать в
config.h локально, в Git не класть).

Запуск: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
Порт: --port /dev/ttyACM0 (Nucleo) или KRUZHOK_PORT. Практика только
на стенде низкого напряжения; удалённое управление приводом не делается.
