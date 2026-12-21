# 38. Встраиваемый Linux: Debian, Buildroot, Yocto, OpenWrt

Короткий ответ: для мини-ПК (N100 и подобные) и Raspberry Pi практический
путь — готовый Debian (или Raspberry Pi OS на его базе), свой образ
собирается скриптом, корень делается read-only с overlay, обновление —
A/B или хотя бы образ целиком с откатом. Buildroot оправдан, когда плата
своя/чужая без нормального Debian, нужен образ 30–150 МБ и быстрый старт.
Yocto — когда продукт серийный, команда и годы поддержки: цена входа
недели–месяцы, а не выходные. OpenWrt — когда устройство по сути роутер.

Зачем человеку с микроконтроллерами: «ПЕРИМЕТР v2» на мини-ПК, камеры,
Telegram, база, веб-морда — это уже не прошивка, а маленькая система.
Вопрос не «запустится ли Python», а переживёт ли она выдернутое питание,
полную SD-карту, зависший сервис и обновление в поле без монитора.

## Карта модуля

| Файл | Что внутри |
|---|---|
| [01-karta-i-cena-vhoda.md](01-karta-i-cena-vhoda.md) | Debian / Buildroot / Yocto / OpenWrt честно: размер, время входа, поддержка, когда что |
| [02-debian-na-mini-pk-i-pi.md](02-debian-na-mini-pk-i-pi.md) | практический путь: установка, свой образ mmdebstrap/debootstrap, systemd-сервис, урезание |
| [03-device-tree-i-zhelezo.md](03-device-tree-i-zhelezo.md) | device tree и overlay, GPIO/I2C/SPI/UART из Linux: libgpiod, i2c-dev, spidev, termios |
| [04-koren-readonly-watchdog.md](04-koren-readonly-watchdog.md) | read-only корень, overlayfs, tmpfs, аппаратный и systemd watchdog, защита SD/eMMC |
| [05-obnovlenie-ab-i-vosstanovlenie.md](05-obnovlenie-ab-i-vosstanovlenie.md) | обновление A/B, подпись образа, откат по счётчику попыток, восстановление «кирпича» |
| [06-openwrt-i-realtime.md](06-openwrt-i-realtime.md) | OpenWrt как система, PREEMPT_RT честно, граница Linux ↔ микроконтроллер |

Примеры в `examples/`: `ab_update.py` — конечный автомат A/B-обновления
с откатом (`--selftest`), `periphery.py` — разбор адресов I2C, кадр UART
с CRC, расчёт делителя SPI (`--selftest`, без железа), `build_image.sh` —
сборка образа Debian через mmdebstrap (по умолчанию `--dry-run`),
`overlay_ro.sh` — включение read-only корня (dry-run), `watchdog_check.sh` —
read-only проверка watchdog, `my-sensor-overlay.dts` — пример overlay
device tree, `myapp.service` — unit с watchdog.

## Три правила, которые держат тему

1. Linux — не микроконтроллер: нет гарантии «успею за 10 мкс», зато есть
   файловая система, сеть, TLS, камеры. Жёсткий real-time отдавай STM32/
   ESP32 рядом, Linux пусть командует и собирает данные.
2. Питание выдернут. Не «если», а «когда». Корень read-only или журнал
   с fsync в нужных местах, данные — отдельно, обновление — с откатом.
3. Образ собирается скриптом из чистого состояния, а не «я настроил руками
   на этой карте». Ручная настройка умирает вместе с картой.

Честно о проверке: примеры прогнаны `--selftest`/`sh -n` на обычной
машине, на Pi/мини-ПК и своей плате в рамках этого модуля не проверялись.
Команды установки пакетов и правки конфигов помечены, где требуют root
и перезагрузки.

Идея: Геннадий Веренич · Реализация: Muse
