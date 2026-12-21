# 05. API управления: контейнеры из программы

Короткий ответ: у Docker есть REST API по unix-сокету
`/var/run/docker.sock`, CLI — просто клиент этого API. Из
Python берут библиотеку `docker` (docker-py), она повторяет
команды CLI объектами. У Podman API совместим с Docker плюс
свой libpod API; та же библиотека docker работает с сокетом
Podman, родная — `podman-py`. Главное предупреждение одно:
доступ к сокету равен root на хосте, API не выставляют в сеть
без TLS и аутентификации никогда.

## REST через сокет руками: понять, что под капотом

```bash
# Список контейнеров
curl -s --unix-socket /var/run/docker.sock \
  http://localhost/v1.44/containers/json?all=1 | python3 -m json.tool

# Запуск, остановка, логи
curl -s -X POST --unix-socket /var/run/docker.sock \
  http://localhost/v1.44/containers/mosquitto/start
curl -s --unix-socket /var/run/docker.sock \
  "http://localhost/v1.44/containers/mosquitto/logs?stdout=1&tail=50"
```

Версия API в пути (`v1.44`) фиксирует контракт; без версии
демон отвечает своей текущей, для скриптов фиксировать.
Создание контейнера — POST с JSON-телом, где все флаги run
лежат полями: Image, Cmd, Env, HostConfig с PortBindings,
Binds, RestartPolicy, Devices. Руками это пишут редко, но
знать полезно: библиотека ниже делает ровно эти запросы.

## Python docker SDK копипастом

Установка на Debian: `apt install python3-docker` или
`pip install docker`. Полный рабочий пример с selftest —
`examples/docker_api.py`, здесь скелет:

```python
import docker

client = docker.from_env()          # сокет из окружения/по умолчанию

# Список и состояние
for c in client.containers.list(all=True):
    print(c.name, c.status, c.image.tags)

# Запуск готового образа
c = client.containers.run(
    "eclipse-mosquitto:2.0.18",
    name="mosquitto",
    detach=True,
    restart_policy={"Name": "unless-stopped"},
    ports={"1883/tcp": ("127.0.0.1", 1883)},
    volumes={"/srv/mosquitto/data": {"bind": "/mosquitto/data", "mode": "rw"}},
)

# Логи, exec, остановка
print(c.logs(tail=50).decode(errors="replace"))
print(c.exec_run("mosquitto_sub -t 'test' -C 1 -W 2").output)
c.stop(timeout=10)
c.remove()

# События: старт/стоп/умирание контейнеров потоком
for event in client.events(decode=True):
    print(event["Type"], event["Action"], event["Actor"]["Attributes"].get("name"))
```

Ошибки SDK: `docker.errors.NotFound` (нет такого контейнера),
`APIError` (демон отказал, текст внутри), `ImageNotFound`.
Скрипт, управляющий стеком, обязан различать «контейнера нет,
создать» и «демон недоступен, кричать», а не падать трейсом.

## Podman API

```bash
systemctl --user enable --now podman.socket
curl -s --unix-socket $XDG_RUNTIME_DIR/podman/podman.sock \
  http://localhost/v1.44/containers/json?all=1
```

Сокет Podman отвечает на Docker-совместимый API, поэтому
`DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock` и та
же библиотека docker работают без правок. Родной libpod API
(`/libpod/...`) даёт то, чего нет у Docker: pod-ы, quadlet,
rootless-специфику; из Python — `pip install podman`.

## Зачем API вообще, если есть compose

- Свой сторож: сервис следит за событиями, при смерти
  контейнера шлёт алерт в Telegram и поднимает заново с
  задержкой и лимитом попыток.
- Динамические задачи: по команде из интерфейса запустить
  контейнер-обработчик на один файл и убрать за собой.
- Инвентаризация: список стеков, версий образов и здоровья
  одним скриптом в отчёт, а не глазами по ps.

Не надо API для обычного поднятия стека: compose декларативен
и переживает перезагрузку, скрипт на API — императивен и его
надо самого кем-то запускать и сторожить.

## Безопасность API

Сокет Docker — root. Монтировать его в контейнер «для
управления соседями» значит отдать этому контейнеру весь хост;
так делают только осознанно и только своему коду. TCP-порт
демона без TLS (2375) в сети — открытая дверь, сканеры находят
за часы. Надо удалённо: SSH-туннель к сокету
(`ssh -L /tmp/docker.sock:/var/run/docker.sock host`) или
`DOCKER_HOST=ssh://user@host`, библиотека docker это умеет.
