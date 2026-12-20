<!-- id: mqtt-mosquitto; section: Связь и интерфейс с ПК; tags: MQTT, Mosquitto, брокер, топики, QoS, retained, LWT, TLS, Home Assistant, discovery, телеметрия, команды, ESP-IDF; platforms: stm32,esp32 -->
# MQTT и брокер Mosquitto для устройств на МК

## Короткий ответ
MQTT — протокол обмена короткими сообщениями через посредника-брокера по модели pub/sub
(publish/subscribe — публикация/подписка): устройство публикует телеметрию в топик (именованный
канал вида `home/kitchen/telemetry`), а подписчики этого топика получают копию; команды идут
обратным топиком `home/kitchen/cmd`. Устройства не знают друг о друге, знает только брокер.
Для МК это один TCP-канал вместо своего протокола с переподключениями, очередями и «кто жив»:
телеметрия вверх, команды вниз, статус и завещание (LWT) — всё в одном соединении, трафик —
десятки-сотни байт, терпим к слабой и рвущейся сети.
Брокер Mosquitto ставится на Debian одной командой `sudo apt install mosquitto mosquitto-clients`
или в Docker; в интернет порт брокера не открывают — снаружи только через Tailscale/VPN.
Без аутентификации (`allow_anonymous false` + пароль + ACL) брокер в любой сети — открытая дверь:
любой публикует команды вашим реле.

## Карта
- Брокер (Mosquitto): принимает соединения, хранит подписки и retained-сообщения, раздаёт копии.
- Клиенты: ESP32 (esp-mqtt в ESP-IDF), STM32 (через Ethernet/шлюз), ПК (`mosquitto_pub/sub`),
  Home Assistant, скрипты на Python/Node на сервере.
- Топик — строка с уровнями через `/`; подписка с wildcards: `+` один уровень, `#` все ниже.
- QoS (Quality of Service — уровень гарантии доставки) 0/1/2, retained (хранимое брокером
  последнее сообщение), LWT (Last Will — завещание при обрыве), keepalive (контроль живости).
- Безопасность: логин/пароль, ACL (списки доступа по топикам), TLS (шифрование канала, порт 8883).
- Discovery: Home Assistant сам находит устройства по config-топикам, без ручной настройки.

## Механизм
Клиент открывает TCP-соединение к брокеру (порт 1883 без TLS, 8883 с TLS), шлёт CONNECT с
client_id, логином/паролем, keepalive и завещанием. Дальше: PUBLISH в топик — брокер раздаёт
всем подписчикам; SUBSCRIBE — брокер начинает присылать чужие публикации. Соединение одно,
двустороннее: команды приходят по тому же каналу, что уходит телеметрия, — не нужен входящий
порт на устройстве и проброс через NAT роутера, устройство само держит исходящее соединение.
Аналогия «брокер — почтовое отделение с абонентскими ящиками по темам» ломается в двух местах:
доставка подписчикам онлайн почти мгновенная, а retained — это не ящик с письмами, а одно
последнее объявление на доске: новое затирает старое.
Keepalive: клиент обещает не молчать дольше N секунд; молчит — шлёт PINGREQ, брокер отвечает
PINGRESP. Молчание дольше 1,5×keepalive — брокер считает соединение мёртвым, публикует LWT
и закрывает. Так «устройство умерло» видно за десятки секунд без опроса.
Persistent session (постоянная сессия, `clean_session=false`): брокер хранит подписки и копит
QoS 1/2 сообщения офлайн-клиенту; для спящего датчика обычно наоборот — clean session и
retained, чтобы не получить ворох устаревших команд при пробуждении.

### Установка Mosquitto на Debian нативно
```bash
sudo apt update && sudo apt install mosquitto mosquitto-clients  # брокер + pub/sub утилиты
sudo systemctl enable --now mosquitto                            # автозапуск и старт сейчас
systemctl status mosquitto                                       # проверка: active (running)
ss -tlnp | grep 1883                                             # слушает ли порт 1883
```
Конфиг `/etc/mosquitto/mosquitto.conf` в Debian только подключает каталог `conf.d`; свой файл
`/etc/mosquitto/conf.d/local.conf`:
```ini
# /etc/mosquitto/conf.d/local.conf
listener 1883                # порт без TLS; только локальная сеть/VPN, не интернет
allow_anonymous false        # без логина/пароля не пускать никого
password_file /etc/mosquitto/passwd   # файл паролей, создаётся mosquitto_passwd
acl_file /etc/mosquitto/acl           # кто в какие топики может писать/читать
persistence true                      # retained и сессии переживают перезапуск брокера
persistence_location /var/lib/mosquitto/
log_dest syslog                       # журнал в systemd-journal: journalctl -u mosquitto
```
```bash
sudo mosquitto_passwd -c /etc/mosquitto/passwd esp32_kitchen  # -c создаёт файл, спросит пароль
sudo mosquitto_passwd /etc/mosquitto/passwd homeassistant     # без -c добавляет пользователя
sudo chown mosquitto:mosquitto /etc/mosquitto/passwd /etc/mosquitto/acl
sudo chmod 640 /etc/mosquitto/passwd
sudo systemctl restart mosquitto
journalctl -u mosquitto -f    # живой журнал: подключения, отказы авторизации
```
ACL `/etc/mosquitto/acl`: каждому устройству — только свои топики, скомпрометированный датчик
не командует чужими реле:
```ini
# /etc/mosquitto/acl
user esp32_kitchen
topic readwrite home/kitchen/#        # своё устройство: телеметрия и команды
topic read home/broadcast/cmd         # общая команда всем — только чтение

user homeassistant
topic readwrite home/#                # HA видит и командует всем
topic readwrite homeassistant/#       # discovery-конфиги
```
Формат: `topic [read|write|readwrite|deny] <шаблон>`; без acl_file любой авторизованный
пользователь может всё — для домашней сети терпимо, для команд реле уже нет.

### Mosquitto в Docker
Когда на сервере уже крутится Docker, брокер удобнее держать там же, данные — в volume:
```yaml
# docker-compose.yml
services:
  mosquitto:
    image: eclipse-mosquitto:2
    container_name: mosquitto
    restart: unless-stopped
    ports:
      - "1883:1883"        # только локальная сеть; наружу не пробрасывать на роутере
      # - "8883:8883"      # TLS, если настроены сертификаты
    volumes:
      - ./mosquitto/config:/mosquitto/config   # mosquitto.conf, passwd, acl
      - ./mosquitto/data:/mosquitto/data       # persistence: retained, сессии
      - ./mosquitto/log:/mosquitto/log
```
Внутри контейнера конфиг `/mosquitto/config/mosquitto.conf` тот же, пути — контейнерные.
Пользователь внутри — `mosquitto` (uid 1883): `sudo chown -R 1883:1883 ./mosquitto`, иначе
брокер не прочитает passwd и упадёт с невнятной ошибкой в логе.
```bash
docker compose up -d && docker compose logs -f mosquitto   # старт и журнал
docker exec -it mosquitto mosquitto_passwd -b /mosquitto/config/passwd esp32_kitchen 'ПАРОЛЬ'
# -b: пароль в командной строке — виден в истории shell; для дома терпимо, лучше интерактивно
```

### TLS: шифрование канала
Честно: в домашней локальной сети за роутером TLS часто избыточен — пароль идёт открытым
текстом, но перехватить его можно только уже внутри сети. TLS обязателен, если трафик идёт
через интернет без VPN (лучше всё равно VPN) или сеть чужая/общая.
Сертификаты: свой CA (центр сертификации) на 10 лет — `openssl` на сервере, на каждое
устройство клиентский сертификат необязателен, хватает проверки сервера + пароль:
```bash
# CA и сертификат сервера (CN/SAN = имя или IP, по которому стучится ESP32!)
openssl req -x509 -newkey rsa:2048 -keyout ca.key -out ca.crt -days 3650 -nodes -subj "/CN=home-ca"
openssl req -newkey rsa:2048 -keyout server.key -out server.csr -nodes -subj "/CN=192.168.1.10"
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 3650 \
  -extfile <(echo "subjectAltName=IP:192.168.1.10")
```
```ini
listener 8883
cafile /etc/mosquitto/certs/ca.crt
certfile /etc/mosquitto/certs/server.crt
keyfile /etc/mosquitto/certs/server.key
allow_anonymous false
password_file /etc/mosquitto/passwd
```
Сложности на МК честно: ESP32 TLS тянет (mbedTLS в ESP-IDF), но +~50–80 КБ flash, секунды на
рукопожатие, нужна проверка времени для срока сертификата (SNTP или отключённая проверка срока —
осознанный компромисс) и CA-сертификат зашит в прошивку: сменили CA — перепрошивать всех.
Let's Encrypt для домашнего брокера неудобен: нужен публичный домен и обновление каждые 90 дней,
устройство должно доверять корню LE (в ESP-IDF есть готовый bundle) — работает для облачного
брокера, дома свой CA проще. STM32 без криптоускорения TLS — тяжело, там шлюз или VPN на роутере.

### Топики, retained, LWT, QoS
Структура топиков — договорённость, которую потом больно менять; закладывать сразу:
```text
home/<устройство>/telemetry   # JSON с измерениями, публикует устройство
home/<устройство>/cmd         # команды устройству, публикует HA/скрипт
home/<устройство>/state       # текущее состояние (реле on/off), retained
home/<устройство>/status      # online/offline, retained + LWT
home/<устройство>/config      # настройки устройству (период, пороги), retained
home/broadcast/cmd            # общая команда (всем выключить)
```
Retained: брокер хранит последнее сообщение топика и сразу отдаёт новому подписчику.
`state` и `status` — retained обязательно: HA перезапустился и мгновенно знает состояние,
а не ждёт следующего периода телеметрии. Команды retained — почти никогда: устройство
перезагрузилось и получило вчерашнюю команду «включи насос» — классическая авария.
Сброс retained: публикация пустого payload с retained-флагом.
LWT (Last Will and Testament): при подключении клиент регистрирует завещание — топик, payload,
QoS, retained. Соединение оборвалось без DISCONNECT (питание, сеть, зависание) — брокер сам
публикует завещание. Пара: при подключении устройство публикует `status=online` retained,
LWT = `status=offline` retained. HA и скрипты видят смерть устройства без опроса.
QoS честно:
- QoS 0 «выстрелил и забыл»: без подтверждения, потеря возможна. Телеметрия раз в минуту —
  идеальный кандидат, следующая придёт через минуту.
- QoS 1 «хотя бы один раз»: подтверждение PUBACK, при потере — повтор, дубли возможны.
  Команды и state: обработчик команды обязан быть идемпотентным (повтор «включи» безвреден;
  «переключи» — нет, команду формулируют как целевое состояние, не как toggle).
- QoS 2 «ровно один раз»: четырёхшаговое рукопожатие, медленно и тяжело. На МК почти никогда
  не нужен: идемпотентная команда + QoS 1 решает ту же задачу дешевле.
Keepalive ориентир 60 с: обрыв виден за ~90 с. Батарейный датчик с deep sleep keepalive не
держит — он подключается, публикует, отключается; живость такого видна по времени последней
телеметрии, а не по LWT.

### Клиент ESP32 на ESP-IDF (esp-mqtt)
Компонент `esp-mqtt` входит в ESP-IDF, включается сам при использовании заголовка `mqtt_client.h`.
```c
#include "mqtt_client.h"   // esp-mqtt: клиент MQTT из состава ESP-IDF
#include "esp_log.h"
static const char *TAG = "mqtt";
static esp_mqtt_client_handle_t s_client; // дескриптор клиента, живёт весь срок программы

static void mqtt_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_handle_t e = data; // событие клиента: подключение, данные, ошибка
    switch (id) {
    case MQTT_EVENT_CONNECTED: // соединение установлено (и после каждого переподключения!)
        ESP_LOGI(TAG, "connected");
        esp_mqtt_client_subscribe(s_client, "home/kitchen/cmd", 1); // подписка QoS 1
        esp_mqtt_client_publish(s_client, "home/kitchen/status", "online", 0, 1, 1);
        // аргументы publish: топик, payload, длина(0=строка), QoS, retained
        break;
    case MQTT_EVENT_DATA: // пришла команда: e->topic/e->topic_len, e->data/e->data_len
        ESP_LOGI(TAG, "cmd %.*s: %.*s", e->topic_len, e->topic, e->data_len, e->data);
        handle_command(e->data, e->data_len); // разбор JSON, НЕ блокировать надолго
        break;
    case MQTT_EVENT_DISCONNECTED:
        ESP_LOGW(TAG, "disconnected, esp-mqtt переподключится сам");
        break;
    default: break;
    }
}

void mqtt_start(void)
{
    esp_mqtt_client_config_t cfg = {
        .broker.address.uri = "mqtt://192.168.1.10:1883", // для TLS: mqtts://...:8883
        .credentials.username = "esp32_kitchen",
        .credentials.authentication.password = CONFIG_MQTT_PASSWORD, // из menuconfig/NVS, не в git
        .session.keepalive = 60,                  // секунды; обрыв виден за ~90 с
        .session.last_will.topic = "home/kitchen/status",   // LWT: завещание
        .session.last_will.msg = "offline",
        .session.last_will.qos = 1,
        .session.last_will.retain = 1,            // offline тоже retained
        // .broker.verification.certificate = ca_crt_pem,  // CA для TLS, зашит в прошивку
    };
    s_client = esp_mqtt_client_init(&cfg);
    esp_mqtt_client_register_event(s_client, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL);
    esp_mqtt_client_start(s_client); // своя задача внутри; переподключение автоматическое
}

void mqtt_publish_telemetry(float temp, float hum, uint32_t uptime_s)
{
    char buf[96];
    int n = snprintf(buf, sizeof buf,
        "{\"temp\":%.1f,\"hum\":%.0f,\"uptime\":%lu}", temp, hum, (unsigned long)uptime_s);
    esp_mqtt_client_publish(s_client, "home/kitchen/telemetry", buf, n, 0, 0); // QoS 0
}
```
Нюансы: подписки восстанавливать в `MQTT_EVENT_CONNECTED` — после переподключения брокер их
не помнит при clean session. Публикация до подключения: esp-mqtt ставит QoS 1/2 в очередь,
QoS 0 теряет — телеметрию до `CONNECTED` не слать или принять потери. Backoff переподключения
esp-mqtt делает сам (настраивается `network.reconnect_timeout_ms`); Wi-Fi при этом поднимает
свой автомат — MQTT поверх, не вместо.

### STM32: честно о вариантах
У STM32 нет встроенного MQTT «из коробки», как esp-mqtt у ESP32. Пути по честности:
1. Шлюз ESP32/UART (чаще всего правильный): STM32 делает своё (измерения, управление), ESP32-C3
   за ~200 руб. держит Wi-Fi+MQTT, между ними UART с простым протоколом (строки JSON или
   бинарные кадры с CRC). STM32 не знает про сеть вообще.
2. Ethernet + LwIP MQTT: у STM32 с Ethernet (F4/F7/H7 с PHY) в LwIP есть MQTT-клиент
   (`lwip/apps/mqtt.h`), работает, но TLS поверх — mbedTLS вручную, памяти и времени заметно.
3. Paho Embedded C поверх любого транспорта (Ethernet, модем): маленькая библиотека, MQTT
   пакеты собирает сама, транспорт даёте вы.
4. Модем SIM800/SIM7600 со встроенным MQTT AT-командами: работает, но AT-автомат капризен,
   для сотовой телеметрии терпимо.
Выбор: есть Ethernet и провод — вариант 2; Wi-Fi нужен — вариант 1, не тащить Wi-Fi-стек в STM32.

### Payload: JSON с цифрами
```json
{"temp":23.4,"hum":41,"co2":612,"rssi":-67,"uptime":86412,"fw":"1.3.2"}
```
```json
{"relay":1,"target_temp":21.5,"cmd_id":1042}
```
Правила: числа числами, не строками; `cmd_id` — счётчик команды, устройство отвечает в `state`
с тем же id, повтор QoS 1 с тем же id игнорируется (идемпотентность). Единицы в имени поля,
если неоднозначно (`pressure_hpa`). Версия прошивки в телеметрии — потом спасибо скажете при
разборе «у кого старая прошивка». Бинарный payload экономит байты, но отладка mosquitto_sub
глазами дороже экономии на домашнем канале; бинарь — для сотового трафика и тысяч устройств.

### Home Assistant discovery
HA слушает `homeassistant/#`; устройство публикует retained config — HA сам создаёт сущность:
```bash
mosquitto_pub -h 192.168.1.10 -u homeassistant -P 'ПАРОЛЬ' -r -t \
  homeassistant/sensor/kitchen_temp/config -m '{
  "name": "Kitchen Temperature",
  "unique_id": "kitchen_temp_1",
  "state_topic": "home/kitchen/telemetry",
  "value_template": "{{ value_json.temp }}",
  "unit_of_measurement": "°C",
  "device_class": "temperature",
  "availability_topic": "home/kitchen/status",
  "payload_available": "online", "payload_not_available": "offline",
  "device": {"identifiers": ["esp32_kitchen"], "name": "Kitchen ESP32", "model": "ESP32-S3"}
}'
```
`availability_topic` связывает сущность с LWT: устройство умерло — HA показывает unavailable,
а не последнее значение как живое. Config публикует само устройство при каждом подключении
(retained), тогда замена брокера/HA не требует ручной настройки. Удаление сущности — пустой
retained в тот же config-топик.

### Тестирование с ПК и мост между брокерами
```bash
# Подписка на всё домашнее (отладка глазами), -v печатает топик перед payload
mosquitto_sub -h 192.168.1.10 -u homeassistant -P 'ПАРОЛЬ' -t 'home/#' -v
# Публикация команды вручную
mosquitto_pub -h 192.168.1.10 -u homeassistant -P 'ПАРОЛЬ' -t home/kitchen/cmd \
  -m '{"relay":1,"cmd_id":1}' -q 1
# Проверка LWT: подписаться на статус, выдернуть питание устройства, ждать ~90 с при keepalive 60
mosquitto_sub -h 192.168.1.10 -u homeassistant -P 'ПАРОЛЬ' -t home/kitchen/status -v
# Сброс retained
mosquitto_pub -h 192.168.1.10 -u homeassistant -P 'ПАРОЛЬ' -t home/kitchen/state -r -n
```
Мост (bridge) между брокерами: локальный Mosquitto дома и второй на даче/VPS синхронизируют
часть топиков; в конфиге одного из них:
```ini
connection dacha-bridge
address vps.example.com:8883        # адрес второго брокера, TLS обязателен через интернет
topic home/dacha/# both 1           # направление both, QoS 1
remote_username bridge_user
remote_password СЕКРЕТ
bridge_cafile /etc/mosquitto/certs/ca.crt
```
Мост — не способ открыть домашний брокер в интернет: соединение инициирует домашний брокер
наружу, входящих портов дома не нужно. Для доступа человека снаружи (телефон, ноутбук) —
Tailscale: брокер слушает только локальную сеть и tailnet-адрес, `listener 1883 100.x.x.x`
привязкой к адресу Tailscale; проброс 1883 на роутере в интернет — гарантированные боты в
логе в первый же день и чужие команды при слабом пароле.

## Цифры
- Трафик: телеметрия JSON ~80 байт раз в минуту ≈ 115 КБ/сутки на устройство; заголовок MQTT
  QoS 0 — 2 байта + топик, TCP/IP добавляет ~40 байт на пакет. Сотовая телеметрия считается
  легко и дёшево, если не слать каждую секунду.
- Задержка: локальная сеть — единицы миллисекунд от публикации до подписчика; через интернет
  с мостом — десятки-сотни мс. Управление реле «в реальном времени» — не сюда, локальная логика.
- Keepalive 60 с → обнаружение смерти ≤90 с; keepalive 10 с → ≤15 с, ценой трафика PINGREQ
  каждые 10 с и чувствительности к кратким провалам Wi-Fi (ложные offline).
- Mosquitto на слабом железе (Raspberry Pi, старый ноутбук): тысячи клиентов, мегабайты RAM;
  домашний масштаб — вообще не нагрузка.
- TLS на ESP32: рукопожатие ориентир 0,5–2 с и десятки КБ RAM на соединение; на батарейном
  датчике с deep sleep это главный расход цикла, считать до выбора.
- Client_id обязан быть уникальным: два клиента с одним id выбивают друг друга по кругу
  (брокер отключает старого) — симптом «подключается-отключается каждую секунду».
- Payload лимит Mosquitto по умолчанию большой (256 МБ протокол), практический на МК —
  буферы esp-mqtt (настраиваются, по умолчанию ~1 КБ на приём): длинный JSON команды режется.

## Примеры
Обычный: ESP32-S3 кухня публикует телеметрию QoS 0 раз в минуту, `state`/`status` retained,
команды QoS 1 с `cmd_id`; HA нашёл устройство по discovery; выдернули питание — через 90 с
HA показал unavailable по LWT.
Граничный: батарейный датчик ESP32-C3 просыпается раз в 5 мин, подключается clean session,
публикует, отключается штатно (DISCONNECT — LWT не срабатывает); живость определяет скрипт
по давности последней телеметрии, статус-топик для него бессмыслен.
Плохой: брокер с `allow_anonymous true` и проброшенным на роутере портом 1883; через неделю
в топиках чужие публикации, реле щёлкает само. Лечение: пароль, ACL, порт закрыть, снаружи
Tailscale. И команды retained: после отключения электричества все устройства получили
вчерашние команды одновременно.

## Практика
- [ ] Mosquitto установлен (apt или Docker), `systemctl status`/`docker compose logs` чистые, persistence включена.
- [ ] `allow_anonymous false`, у каждого устройства свой пользователь, пароли не в git и не одинаковые.
- [ ] ACL: устройство пишет/читает только свои топики; проверка чужим пользователем отклоняется в логе.
- [ ] Структура топиков зафиксирована письменно: telemetry/cmd/state/status/config, имена устройств стабильны.
- [ ] `state` и `status` — retained; команды retained запрещены; сброс retained пустой публикацией проверен.
- [ ] LWT настроен: выдернуть питание — `status=offline` пришёл за ~1,5×keepalive, HA показал unavailable.
- [ ] QoS выбран по смыслу: телеметрия 0, команды/state 1; обработчик команд идемпотентен, есть `cmd_id`.
- [ ] Подписки восстанавливаются в обработчике CONNECTED; переподключение проверено перезапуском брокера.
- [ ] Client_id уникален у каждого устройства (MAC/серийник в составе), дублей в логе брокера нет.
- [ ] Отладка с ПК: `mosquitto_sub -t 'home/#' -v` показывает телеметрию, ручная команда `mosquitto_pub` выполняется.
- [ ] Discovery: HA сам создал сущности по config-топикам, availability связана со status/LWT.
- [ ] Снаружи доступ только через Tailscale/VPN или мост с TLS; порт 1883 на роутере не проброшен.
- [ ] TLS включён там, где трафик выходит за доверенную сеть; CA и срок сертификатов записаны, план замены есть.
- [ ] Устройство без брокера не зависает: локальная логика (термостат, защита) работает офлайн, MQTT — надстройка.

## Ошибки и мифы
1. Retained-команды: вчерашняя команда выполняется после каждой перезагрузки устройства.
2. Одинаковый client_id у двух устройств — вечный цикл взаимных отключений, ищется в логе брокера.
3. Подписка один раз при старте без восстановления после переподключения — команды «перестали приходить».
4. Toggle-команда («переключи реле») при QoS 1: дубль доставки = реле вернулось обратно.
5. Пароль брокера в публичном репозитории или один пароль на всех устройствах и HA.
Миф: «MQTT — это для облака и тысяч устройств, дома избыточен». Дома он как раз заменяет
самописный протокол с сокетами: брокер на Debian, устройства не знают адресов друг друга,
HA подхватывает всё сам. Избыточен он для одной кнопки и одного реле в одной комнате.

## Границы
MQTT не заменяет локальную логику безопасности: защита от перегрева, концевики, watchdog —
в устройстве, брокер может лежать. Жёсткое реальное время (миллисекунды, синхронность) — не
MQTT. Нет сети вообще — ESP-NOW/RS485 локально, шлюз публикует в MQTT.
need_info: где живёт брокер (Debian-сервер, Pi, VPS), сколько устройств, нужна ли HA, доступ
снаружи, батарейные ли устройства, STM32 с Ethernet или через шлюз.
need_manual: документация esp-mqtt в ESP-IDF (конфиг, события, TLS), man mosquitto.conf
(ACL, bridge, listener), документация Home Assistant MQTT discovery, LwIP MQTT API для STM32.

## Итог
Брокер с паролями и ACL, топики telemetry/cmd/state/status, retained только состоянию, LWT —
смерти, QoS по смыслу, снаружи Tailscale — и устройства общаются без самописного протокола.
Следующие шаги: 1) Mosquitto на Debian + пользователи/ACL; 2) ESP32 клиент с LWT и подпиской
в CONNECTED; 3) проверка выдергиванием питания и ручной командой с ПК.
