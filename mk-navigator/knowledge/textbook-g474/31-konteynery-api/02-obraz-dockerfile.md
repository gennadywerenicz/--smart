# 02. Образ и Dockerfile: собрать свой сервис

Короткий ответ: Dockerfile — рецепт слоёв. Каждая инструкция —
слой, кэш переиспользуется, пока не изменились входные файлы.
Порядок инструкций поэтому не косметика: редко меняющееся
(зависимости) — раньше, часто меняющееся (код) — позже, иначе
каждая правка кода пересобирает всё.

## Dockerfile копипастом: Python-сервис

```dockerfile
# Базовый образ зафиксирован тегом; slim = без лишнего, ~50 МБ
FROM python:3.12-slim

# Не root внутри контейнера: отдельный юзер без прав
RUN useradd --create-home app
WORKDIR /app

# Зависимости отдельным слоем ДО кода: кэш живёт, пока
# requirements.txt не изменился
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Код последним слоем
COPY app.py .

USER app
EXPOSE 8080
# exec-форма: процесс получает сигналы напрямую, SIGTERM при stop
CMD ["python3", "app.py"]
```

Сборка и запуск:

```bash
docker build -t myservice:1.0 .
docker run -d --name myservice -p 8080:8080 myservice:1.0
# Podman: те же команды с podman вместо docker
```

Инструкции, которые встречаются всегда:

| Инструкция | Смысл | Ловушка |
|---|---|---|
| FROM | базовый образ | latest = сюрприз при пересборке |
| COPY | файлы из контекста сборки в образ | копирует всё, что не в .dockerignore, включая секреты |
| RUN | команда при сборке, новый слой | `apt update` и `install` в разных RUN = кэш со старыми списками |
| ENV | переменная окружения образа | секреты в ENV видны в `docker inspect` всем |
| EXPOSE | документация порта | сам порт не публикует, публикует -p |
| USER | юзер процесса | без него процесс — root внутри |
| ENTRYPOINT/CMD | что запускать | shell-форма CMD ломает доставку SIGTERM |
| VOLUME | точка данных | лучше явно задавать тома при запуске/compose |

## .dockerignore — обязателен

Контекст сборки — вся папка, из которой строите. Без
`.dockerignore` в образ уедут `.git`, виртуалки, базы и ключи:

```gitignore
.git
__pycache__
*.db
.env
*.key
venv
```

Проверка, что уехало: `docker run --rm myservice:1.0 ls -la /app`
и `docker history myservice:1.0` — слои с размерами.

## Multi-stage: сборка отдельно, рантайм отдельно

Когда для сборки нужен компилятор, а в образе он лишний:

```dockerfile
FROM python:3.12 AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

FROM python:3.12-slim
COPY --from=build /install /usr/local
WORKDIR /app
COPY app.py .
USER 1000
CMD ["python3", "app.py"]
```

Итоговый образ без компилятора и кэшей pip — меньше и меньше
поверхность атаки. Для C-сервиса та же схема: gcc в build,
в финале только бинарник на slim или distroless.

## Теги, digest, реестр

```bash
docker tag myservice:1.0 ghcr.io/gennadywerenicz/myservice:1.0
docker push ghcr.io/gennadywerenicz/myservice:1.0
docker images --digests        # digest для фиксации
```

Правило: свой образ тегировать версией, чужой в compose
фиксировать тегом, критичный — digest. `latest` допустим
только руками на столе, не в стеке, который живёт.

## Multi-arch: собрал на ноутбуке, запустил на ARM

Мини-ПК x86_64, Raspberry arm64 — образы разные. Buildx
собирает оба из одного Dockerfile:

```bash
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ghcr.io/gennadywerenicz/myservice:1.0 --push .
```

Ловушка: базовый образ должен существовать под обе архитектуры
(python, mosquitto, grafana — есть; случайный образ с Hub —
проверять до того, как стек на него завязан). Podman умеет то
же: `podman build --platform linux/amd64,linux/arm64 --manifest`.

## Размер и гигиена

- slim/alpine базы: alpine меньше, но musl вместо glibc —
  колёса pip могут не встать и собираться из исходников.
  Для Python slim предсказуемее.
- `pip install --no-cache-dir`, apt с
  `--no-install-recommends` и чисткой списков в том же RUN.
- Один процесс на контейнер. Два демона в одном — нет
  нормального restart и логов по отдельности; стек собирает
  compose, а не supervisord внутри.
- HEALTHCHECK в Dockerfile или compose: без него «контейнер
  запущен» не значит «сервис отвечает» (раздел 04).
