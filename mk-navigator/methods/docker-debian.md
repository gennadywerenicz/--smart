<!-- id: docker-debian; section: Связь и интерфейс с ПК; tags: Docker, Debian, контейнер, compose, Mosquitto, Headscale, Grafana, InfluxDB, volumes, restart, бэкап, без Docker, systemd, apt; platforms: stm32,esp32,debian -->
# Docker на Debian и без него: сервисы для МК

## Короткий ответ
Docker нужен, когда на шлюзе живёт стек сервисов — MQTT-брокер Mosquitto, Headscale, Grafana
с InfluxDB, — и хочется ставить/обновлять/сносить их одной командой, не засоряя систему.
Один сервис — ставьте нативно пакетом Debian и systemd: проще, легче, отладка прозрачнее.
Стек из трёх и более, чужие версии и «поставил на ноутбуке — перенёс на Raspberry» — Docker Compose.
Честно про цену: Docker — это демон с правами root, гигабайты образов и ещё один слой между
вами и логами; на слабом железе это заметно, но терпимо, если не тащить лишнее.
Ставить Docker — из официального репозитория Docker, а не `docker.io` из Debian: в Debian
версия старше и без compose-плагина из коробки (разница ниже).

## Карта
- Образ (image): неизменяемый шаблон файловой системы сервиса, качается из реестра (Docker Hub).
- Контейнер: запущенный экземпляр образа; пересоздаётся свободно, данные внутри него не живут.
- Volume: место, где данные переживают пересоздание контейнера; named volume управляет Docker,
  bind mount — обычная папка на хосте, видимая и бэкапируемая обычными средствами.
- Compose: файл `compose.yaml`, где стек описан целиком; `docker compose up -d` поднимает всё.
- Сеть compose: сервисы видят друг друга по именам (`mosquitto:1883`), наружу публикуются
  только явно указанные порты.
- Нативно: пакет apt + конфиг в `/etc` + systemd-юнит; обновление — `apt upgrade` вместе с системой.
- Restart policy: `restart: unless-stopped` — контейнер сам встаёт после перезагрузки и падений.

## Механизм
Контейнер — не виртуальная машина: ядро общее с хостом, изолированы файловая система, сеть и
процессы (namespaces/cgroups). Поэтому старт быстрый, накладные расходы малы, но и «песочница»
не абсолютная: опубликованный порт контейнера обходит ufw (Docker пишет свои правила iptables),
а доступ к группе `docker` равен root — кто может запускать контейнеры, тот монтирует `/` хоста
и становится root. Аналогия «контейнер — как отдельная коробка с сервисом» ломается на данных:
коробку выбрасывают при каждом обновлении, поэтому всё ценное — только в volumes/bind mounts,
и бэкапятся именно они, а не контейнер.

## Цифры
- Демон Docker в простое: ориентир десятки МБ RAM; образы: Mosquitto ориентир ~10 МБ,
  Headscale десятки МБ, Grafana ориентир ~300–400 МБ, InfluxDB ориентир ~300 МБ — диск считать заранее.
- Логи контейнеров без лимита растут бесконечно; на SD-карте Raspberry это смерть карты и места —
  лимит обязателен (см. daemon.json ниже), ориентир 10 МБ × 3 файла на контейнер.
- Raspberry Pi / старый ноутбук: стек Mosquitto+Grafana+InfluxDB живёт на 1–2 ГБ RAM ориентир,
  InfluxDB — самый тяжёлый; arm64-образы проверять до установки (у Grafana/InfluxDB/Mosquitto есть).
- Нативная установка того же Mosquitto: пакет ориентир единицы МБ, RAM ориентир ~5–15 МБ —
  на слабом железе нативно заметно легче, чем тот же сервис в контейнере с демоном рядом.
- Обновление: compose — `pull` + `up -d`, минуты и откат сменой тега; нативно — `apt upgrade`,
  версия та, что в репозитории, откат сложнее.

## Примеры
### Установка Docker из официального репозитория
```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
  https://download.docker.com/linux/debian \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world        # проверка: образ скачался, контейнер отработал
sudo usermod -aG docker $USER           # docker без sudo; перелогиниться. Помнить: это равно root
```
Честно про `docker.io` из Debian: ставится одной командой без чужих репозиториев и обновляется
с системой, но версия заметно старше, compose — отдельным пакетом `docker-compose` (старый v1
или плагин, как повезёт с релизом), свежие образы и документация в интернете рассчитаны на
официальный Docker. Для шлюза, который живёт годами, официальный репозиторий практичнее.
Лимит логов сразу, до первого стека — `/etc/docker/daemon.json`:
```json
{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "3" } }
```
Затем `sudo systemctl restart docker`. Действует на новые контейнеры.

### Compose: Mosquitto
Папка проекта `~/stack/`, внутри `compose.yaml` и конфиги; bind mounts — данные видны обычными файлами:
```yaml
services:
  mosquitto:
    image: eclipse-mosquitto:2          # версия зафиксирована, не latest
    container_name: mosquitto
    restart: unless-stopped
    ports:
      - "127.0.0.1:1883:1883"            # только локально/tailnet, не наружу; для LAN — IP шлюза
    volumes:
      - ./mosquitto/config:/mosquitto/config
      - ./mosquitto/data:/mosquitto/data
      - ./mosquitto/log:/mosquitto/log
```
`mosquitto/config/mosquitto.conf` (анонимный доступ выключен, пароль обязателен):
```
listener 1883
allow_anonymous false
password_file /mosquitto/config/passwd
persistence true
persistence_location /mosquitto/data/
```
Пароль создать внутри контейнера: `docker compose exec mosquitto mosquitto_passwd -c /mosquitto/config/passwd hen`,
затем `docker compose restart mosquitto`. Проверка: `mosquitto_pub -h 127.0.0.1 -u hen -P '...' -t test -m privet`.

### Compose: Headscale
```yaml
services:
  headscale:
    image: headscale/headscale:0.23     # зафиксировать версию под свой конфиг (need_manual)
    container_name: headscale
    restart: unless-stopped
    command: serve
    ports:
      - "127.0.0.1:8080:8080"            # снаружи только через Caddy/nginx с TLS
    volumes:
      - ./headscale/config:/etc/headscale
      - ./headscale/data:/var/lib/headscale
```
Конфиг `headscale/config/config.yaml` — тот же, что в методике tailscale-headscale; CLI внутри:
`docker compose exec headscale headscale users create hen`. Reverse proxy (Caddy) можно держать
нативно на хосте — меньше движущихся частей на границе с интернетом.

### Compose: Grafana + InfluxDB
```yaml
services:
  influxdb:
    image: influxdb:2.7
    container_name: influxdb
    restart: unless-stopped
    environment:
      - DOCKER_INFLUXDB_INIT_MODE=setup
      - DOCKER_INFLUXDB_INIT_USERNAME=admin
      - DOCKER_INFLUXDB_INIT_PASSWORD=СМЕНИТЬ_ДЛИННЫЙ_ПАРОЛЬ
      - DOCKER_INFLUXDB_INIT_ORG=home
      - DOCKER_INFLUXDB_INIT_BUCKET=sensors
      - DOCKER_INFLUXDB_INIT_ADMIN_TOKEN=СМЕНИТЬ_ДЛИННЫЙ_ТОКЕН
    ports:
      - "127.0.0.1:8086:8086"
    volumes:
      - ./influxdb/data:/var/lib/influxdb2
      - ./influxdb/config:/etc/influxdb2
  grafana:
    image: grafana/grafana:11.2.0
    container_name: grafana
    restart: unless-stopped
    depends_on:
      - influxdb
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=СМЕНИТЬ_ПАРОЛЬ
    ports:
      - "127.0.0.1:3000:3000"            # доступ через tailnet/SSH-туннель, не наружу
    volumes:
      - ./grafana/data:/var/lib/grafana
```
Пароли/токены в compose — в файл `.env` рядом (права 600, вне git) и подстановка `${VAR}`;
в примере выше — чтобы было видно, что именно задавать. Grafana ходит в InfluxDB по имени
`http://influxdb:8086` внутри сети compose, а не по localhost.
Повседневные команды:
```bash
docker compose up -d            # поднять/обновить стек по compose.yaml
docker compose ps               # что живёт, порты, статус
docker compose logs -f mosquitto  # логи одного сервиса (Ctrl+C — выйти из просмотра)
docker compose exec mosquitto sh  # shell внутри контейнера для отладки
docker compose pull && docker compose up -d   # обновление образов до зафиксированных тегов
docker compose down             # остановить и убрать контейнеры; данные в bind mounts целы
docker stats                    # потребление CPU/RAM по контейнерам — смотреть на слабом железе
```
Осторожно: `docker compose down -v` удаляет named volumes — данные пропадут; `docker system prune -a`
сносит все неиспользуемые образы (место освободит, но перекачивать придётся всё). Обновление —
сначала бэкап, потом pull; откат — вернуть прежний тег в compose.yaml и `up -d`.

### Бэкап volumes
С bind mounts бэкап — обычный архив папки проекта; сервисы с базами (InfluxDB) останавливать
или использовать их родной backup, иначе архив может поймать базу на полуслове:
```bash
cd ~/stack && docker compose stop
tar czf ~/backup-stack-$(date +%F).tar.gz compose.yaml .env mosquitto headscale influxdb grafana
docker compose start
```
Архив унести с машины (другой диск/ПК): бэкап на том же диске — не бэкап. Восстановление —
распаковать в пустую папку, `docker compose up -d`, проверить логи и данные. Named volumes
(если использовали их) лежат в `/var/lib/docker/volumes/<имя>/_data` и требуют root для чтения —
ещё причина для домашнего стека предпочитать bind mounts: всё видно, бэкапится и чинится руками.

### Без Docker: те же сервисы нативно
Mosquitto есть в Debian — самый лёгкий путь для одного брокера:
```bash
sudo apt install -y mosquitto mosquitto-clients
sudo systemctl enable --now mosquitto
sudo mosquitto_passwd -c /etc/mosquitto/passwd hen   # файл паролей, права потом проверить
```
В `/etc/mosquitto/mosquitto.conf` добавить `listener 1883`, `allow_anonymous false`,
`password_file /etc/mosquitto/passwd`, затем `sudo systemctl restart mosquitto`;
логи — `journalctl -u mosquitto -f`. Данные и конфиги: `/etc/mosquitto/`, `/var/lib/mosquitto/`.
Grafana и InfluxDB в репозиториях Debian нет — нативно они ставятся из репозиториев вендоров
(apt.grafana.com и repos.influxdata.com, ключ + sources list по их документации, need_manual),
дальше обычные systemd-юниты: `sudo systemctl enable --now grafana-server influxdb`,
конфиги `/etc/grafana/grafana.ini` и `/etc/influxdb/config.toml`, данные `/var/lib/grafana`,
`/var/lib/influxdb`. Headscale нативно — пакет .deb из релизов проекта (см. tailscale-headscale).
Обновление всего нативного — `sudo apt update && sudo apt upgrade` вместе с системой;
бэкап — архив `/etc/<сервис>` + `/var/lib/<сервис>` при остановленном сервисе, плюс список
пакетов `dpkg --get-selections > packages.txt`, чтобы восстановить машину с нуля.

### Сравнение и выбор
| Критерий | Docker Compose | Нативно (apt + systemd) |
|---|---|---|
| Изоляция | Своя ФС и сеть у каждого сервиса | Общая система, конфиги в /etc |
| Обновление | pull + up, откат сменой тега | apt upgrade, откат трудный |
| Версии | Любая, зафиксирована тегом | Та, что в репозитории |
| Потребление | Демон + образы, сотни МБ диска | Минимум, пакет и данные |
| Отладка | logs/exec внутри контейнера, слой абстракции | journalctl, файлы на месте |
| Перенос на другую машину | Папка проекта + up -d | Установка пакетов + конфиги заново |
| Права/безопасность | Группа docker = root, порты обходят ufw | Обычные пользователи сервисов |
Рекомендация: один сервис (только Mosquitto) — нативно, не тащить Docker ради одного брокера.
Стек из трёх и более (брокер + база + дашборд, Headscale с прокси) — compose: версии зафиксированы,
перенос и бэкап папкой, система чистая. Слабое железо с одним-двумя сервисами — нативно;
новичку с полным стеком — compose по готовому примеру, но с пониманием volumes и портов.
Обычный сценарий: шлюз на старом ноутбуке, compose-стек Mosquitto+InfluxDB+Grafana, порты только
на 127.0.0.1 и tailnet-адрес, бэкап папки раз в неделю. Граничный: SD-карта Raspberry — логи
ограничены, данные InfluxDB на USB-SSD, иначе карта умрёт от записи. Плохой: `latest` везде,
порты `1883:1883` наружу в интернет, данные только внутри контейнера без volume — первое же
обновление или сканер извне заканчивают историю.

## Практика
- [ ] Решено по числу сервисов: один — нативно, стек 3+ — compose; Docker не ставится «на всякий случай».
- [ ] Docker из официального репозитория (или осознанно docker.io), `hello-world` отработал, демон в автозагрузке.
- [ ] Понимаю: группа docker = root; в группу добавлен только свой пользователь.
- [ ] Лимит логов в daemon.json задан до запуска стека; на SD-карте данные вынесены на SSD/диск.
- [ ] Образы с зафиксированными тегами версий, не latest; arm64 проверен для Raspberry.
- [ ] Все данные — в bind mounts/volumes; пересоздание контейнера данные не теряет (проверено).
- [ ] Порты опубликованы только на 127.0.0.1/tailnet/LAN-адрес; наружу в интернет ничего не торчит, ufw не считается защитой от Docker.
- [ ] Пароли и токены в `.env` с правами 600 вне git; пароли по умолчанию сменены везде.
- [ ] `restart: unless-stopped` у всех сервисов; перезагрузка шлюза поднимает стек сама (проверено).
- [ ] Логи смотрятся: `docker compose logs` / `journalctl -u`; потребление видно в `docker stats`.
- [ ] Бэкап папки стека (или /etc + /var/lib нативно) делается и уносится с машины; восстановление проверено хоть раз.
- [ ] Обновление по процедуре: бэкап → pull/apt upgrade → проверка логов; откат известен.
- [ ] Mosquitto с паролем и без анонимного доступа в обоих вариантах установки.

## Ошибки и мифы
1. Данные внутри контейнера без volume — `docker compose down`/обновление стёрло базу и настройки.
2. Порт опубликован как `1883:1883` — брокер виден из интернета в обход ufw; привязывать к адресу.
3. `latest` в образах — однажды обновление приносит несовместимую версию и стек не встаёт.
4. Логи без лимита на SD-карте — диск забит, карта изношена, сервисы падают по ENOSPC.
5. Группа docker выдана «чтобы не писать sudo» всем подряд — это раздача root.
6. `docker compose down -v` по привычке — named volumes с данными удалены безвозвратно.
Миф: «Docker — это изоляция и безопасность». Изоляция есть, но демон root, порты обходят
файрвол, а образ из Docker Hub — чужой код; безопасность дают привязка портов, пароли и tailnet,
а не сам факт контейнера.

## Границы
Docker не нужен на самом МК и не заменяет шлюз: сервисы живут на Linux-машине, МК ходят к ним
по MQTT/HTTP. Для одного брокера на роутере с OpenWrt — пакет mosquitto из репозитория OpenWrt,
Docker там лишний. Kubernetes и оркестрация для домашнего стека — избыточны, compose хватает.
need_info: какое железо шлюза (RAM, диск/SD, arm64 или x86), какие сервисы и сколько,
нужен ли доступ снаружи (tailnet) или только LAN, готовность держать чужие репозитории apt.
need_manual: документация Docker (установка под ваш релиз Debian, compose, daemon.json) и
вендоров Grafana/InfluxDB/Headscale (репозитории, теги образов, конфиги версий) (need_manual).

## Итог
Один сервис — нативно через apt и systemd; стек — compose с зафиксированными тегами, bind mounts,
портами только внутрь и бэкапом папки. Docker из официального репозитория, логи ограничены,
группа docker — как root.
Следующие шаги: 1) выбрать вариант по числу сервисов; 2) поднять Mosquitto с паролем;
3) бэкап и проверка перезагрузкой шлюза.
