# 04. Compose: стек одним файлом

Короткий ответ: compose.yaml описывает стек целиком — сервисы,
сети, тома, порядок старта и healthcheck. `docker compose up -d`
поднимает всё, `down` гасит, файл лежит в гите рядом с проектом
и является документацией, как стек устроен. Это главный способ
жить с контейнерами дольше одного вечера.

## compose.yaml копипастом: брокер + свой сервис

```yaml
services:
  mosquitto:
    image: eclipse-mosquitto:2.0.18
    restart: unless-stopped
    ports:
      - "127.0.0.1:1883:1883"
    volumes:
      - ./mosquitto/config:/mosquitto/config:ro
      - ./mosquitto/data:/mosquitto/data
    healthcheck:
      test: ["CMD", "mosquitto_sub", "-t", "$$SYS/broker/uptime", "-C", "1"]
      interval: 10s
      timeout: 3s
      retries: 3

  app:
    build: .
    image: myservice:1.0
    restart: unless-stopped
    environment:
      MQTT_HOST: mosquitto      # имя сервиса = DNS-имя в сети compose
      MQTT_PORT: "1883"
    ports:
      - "127.0.0.1:8080:8080"
    volumes:
      - ./data:/app/data
    depends_on:
      mosquitto:
        condition: service_healthy
```

Команды на каждый день:

```bash
docker compose up -d          # поднять стек фоном
docker compose ps             # кто жив и здоров ли
docker compose logs -f app    # логи одного сервиса
docker compose pull           # скачать свежие образы по тегам
docker compose up -d          # пересоздать изменившиеся
docker compose down           # погасить и убрать контейнеры и сеть
docker compose down -v        # плюс удалить named volumes: данные долой
```

Podman: `podman compose up -d` при установленном провайдере
или `podman-compose up -d`. Файл тот же.

## Поля, которые надо знать

| Поле | Смысл и ловушки |
|---|---|
| `image` + `build` | build собирает локально, image именует результат; без image каждая машина назовёт образ по-своему |
| `ports` | та же публикация, что -p; адрес 127.0.0.1 слева закрывает от сети |
| `volumes` | bind `./data:/app/data` относителен файлу compose; named тома объявляют внизу в `volumes:` |
| `environment` / `env_file` | настройки; секреты в `.env` рядом, не в гите |
| `depends_on` | порядок старта, не готовность; готовность — только с healthcheck и `condition: service_healthy` |
| `healthcheck` | команда внутри контейнера; без неё ps показывает up, а сервис мёртв |
| `restart` | unless-stopped для живых стеков |
| `networks` | по умолчанию одна сеть на проект, имена сервисов резолвятся; две сети — когда фронт не должен видеть базу напрямую |
| `profiles` | необязательные сервисы: `docker compose --profile debug up` |
| `deploy.resources.limits` | лимиты памяти/CPU в compose-синтаксисе |

Переменные в compose: `${VAR}` подставляется из окружения и
`.env` рядом с файлом. `${VAR:?ошибка}` упадёт с понятным
текстом, если переменная не задана, — лучше, чем пустой пароль
молча.

## Обновление и откат

Обновление: поменять тег в файле, `pull`, `up -d`. Compose
пересоздаёт только изменившиеся сервисы, данные в томах целы.
Откат: вернуть старый тег, `up -d`. Поэтому тег фиксируют, а
latest в стеке запрещён: с latest обновление приедет при
случайном pull и откатывать будет некуда — старый образ могут
уже удалить чисткой.

Перед обновлением базы или брокера — бэкап тома (раздел 06).
Новая версия может мигрировать формат данных необратимо, и
откат тега тогда не спасёт.

## Несколько стеков и имена

Имя проекта compose берёт из папки; контейнеры называются
`папка-сервис-1`. Явно: `docker compose -p perimetr up -d` или
`name:` в файле. Два стека с одинаковыми опубликованными
портами не встанут — второй упадёт с «port is already
allocated», это диагностика, а не баг.

## Что compose не умеет

Compose — один хост. Несколько машин, самовосстановление
кластера, балансировка — Kubernetes, дома не нужен. Секреты
compose хранит слабо (env), для домашнего стека это принимают
осознанно. Автоперезапуск при обновлении образа сам compose не
делает: pull руками или watchtower, который для дома чаще вред,
чем польза, — обновление должно быть событием, а не сюрпризом.
