# 06. Debian: установка, файлы, диагностика, бэкап

Короткий ответ: Docker на Debian ставят из официального
репозитория Docker, Podman — обычным пакетом Debian. Файлы,
которые крутят руками: `/etc/docker/daemon.json` у Docker,
`/etc/containers/` и quadlet-юниты у Podman, compose.yaml и
.env у стека. Диагностика идёт по слоям: демон жив, образ есть,
контейнер стартовал, healthcheck зелёный, порт слушается,
данные в томе.

## Установка

Docker из официального репозитория (в Debian свой `docker.io`
старше и без compose-плагина из коробки):

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
  https://download.docker.com/linux/debian \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

Группа docker = root, добавлять себя в неё осознанно:
`sudo usermod -aG docker $USER` и перелогин. Без группы все
команды через sudo, что честнее на общем сервере.

Podman проще:

```bash
sudo apt install -y podman
podman run --rm hello-world
```

Rootless работает сразу от юзера. Для автоподнятия после
перезагрузки rootless-контейнеров нужен linger:
`loginctl enable-linger $USER`, иначе юзерские сервисы умрут
при выходе из сессии.

## Файлы, где что крутить

| Файл | Что настраивает |
|---|---|
| `/etc/docker/daemon.json` | лимит логов, зеркала реестра, data-root, адресные пулы сетей |
| `~/.docker/config.json` | логины в реестры, контекст по умолчанию |
| `/etc/containers/containers.conf` | Podman: cgroup manager, лог-драйвер, сеть по умолчанию |
| `/etc/containers/registries.conf` | короткие имена образов, зеркала |
| `~/.config/containers/systemd/*.container` | quadlet: контейнер как systemd-юнит пользователя |
| `compose.yaml`, `.env` | стек и его переменные |
| `/var/lib/docker/` | данные демона: образы, тома, логи; руками не трогать |
| `~/.local/share/containers/` | то же у rootless Podman |

daemon.json минимум для домашнего хоста — лимит логов, иначе
логи растут, пока не кончится диск:

```json
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" }
}
```

После правки: `sudo systemctl restart docker`. Действует на
новые контейнеры, старые пересоздать.

Quadlet — родной способ Podman жить под systemd вместо compose:

```ini
# ~/.config/containers/systemd/mosquitto.container
[Container]
Image=eclipse-mosquitto:2.0.18
PublishPort=127.0.0.1:1883:1883
Volume=/srv/mosquitto/data:/mosquitto/data

[Service]
Restart=always

[Install]
WantedBy=default.target
```

`systemctl --user daemon-reload && systemctl --user start
mosquitto`. Логи — journald, зависимости — обычными юнитами.
Для одного-двух сервисов на Debian это честнее compose.

## Диагностика по симптомам

| Симптом | Проверка | Частая причина |
|---|---|---|
| `Cannot connect to the Docker daemon` | `systemctl status docker`, права на сокет | демон не запущен; юзер не в группе docker |
| Контейнер `Exited (1)` сразу | `docker logs имя` | сервис упал на конфиге/правах; логи говорят прямо |
| `port is already allocated` | `ss -tlnp \| grep порт` | порт занят другим стеком или нативным сервисом |
| Сервис up, но не отвечает | `docker ps` колонка health, `exec` внутрь, `curl localhost:порт` | healthcheck нет, сервис висит; порт опубликован не на тот интерфейс |
| Permission denied в логах | UID процесса в образе против владельца bind папки | chown папки или `user:` в compose |
| Данные пропали после обновления | был ли том в compose | данные жили в записываемом слое контейнера |
| Диск кончился | `docker system df`, `du` по /var/lib/docker | логи без лимита, старые образы, висячие тома |
| Контейнер в цикле рестарта | `inspect` RestartCount, логи | restart прячет падение; чинить причину |
| Из контейнера не виден хост | localhost внутри — сам контейнер | host-gateway, раздел 03 |
| Образ не качается | `docker pull` руками, DNS, зеркало | реестр недоступен, тег опечатан, нет arm64 сборки |

Порядок разбора: `docker compose ps` → `logs` упавшего →
`inspect` (mounts, ports, restart count) → `exec` внутрь и
проверка руками → сеть `ss` на хосте. Девять из десяти случаев
закрываются логами, которые никто не посмотрел.

## Бэкап и чистка

Бэкапится том, не контейнер. Bind mount — обычная папка,
бэкап любым средством с остановкой сервиса или снапшотом.
Named volume:

```bash
docker run --rm -v appdata:/data -v "$PWD":/backup \
  busybox tar czf /backup/appdata-$(date +%F).tar.gz -C /data .
```

Восстановление — обратная распаковка в пустой том. Проверка
бэкапа — развернуть в тестовый стек, а не верить tar.

Чистка: `docker image prune` (висячие образы),
`docker container prune` (остановленные), `docker volume
prune` — осторожно, удаляет тома без контейнеров, среди них
могут быть данные остановленного стека. `docker system prune
-a --volumes` на живом хосте — только когда точно знаете, что
всё ценное в bind mount и бэкапе.

## Практика с проверяемым результатом

1. Поднять examples/compose.yaml, `docker compose ps` —
   оба сервиса up, mosquitto healthy.
2. Опубликовать и прочитать сообщение mosquitto_pub/sub через
   опубликованный порт; снаружи с другой машины порт закрыт
   (публикация на 127.0.0.1).
3. Пересоздать стек `down` + `up -d`, данные в ./data на месте.
4. Убить процесс app внутри, увидеть restart и запись в логах.
5. `examples/docker_api.py` без аргументов — список контейнеров
   из Python; `--selftest` зелёный без Docker вообще.
6. Сделать бэкап тома tar-ом и развернуть обратно в пустой том.

## Ошибки и мифы

- «Контейнер — лёгкая виртуальная машина»: ядро общее, чужая
  архитектура и чужое ядро не появятся.
- «Всё в контейнере, значит бэкап не нужен»: наоборот, данные
  в томах бэкапят отдельно и проверяют.
- «latest сам обновится и будет лучше»: обновится молча и
  сломается ночью; тег фиксируют.
- «ufw закрыл порт»: публикация Docker обходит ufw.
- «Группа docker для удобства»: это root.
- «Compose и Kubernetes — одно и то же, только размер»:
  compose один хост, Kubernetes кластер; дома compose и quadlet.

Итог одной фразой: контейнер — процесс с изоляцией ядра и
образом файловой системы, данные живут в томах, стек описывает
compose или quadlet, управление из кода — API по сокету, а
доступ к сокету равен root.
