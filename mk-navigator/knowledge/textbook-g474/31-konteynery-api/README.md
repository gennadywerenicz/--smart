# 31. Контейнеры и их API: Docker, Podman, compose, управление из кода

Короткий ответ: контейнер — это обычный процесс на общем с хостом
ядре Linux, которому ядро же выдало отдельную файловую систему,
сеть и вид на процессы (namespaces) и лимиты ресурсов (cgroups).
Образ — неизменяемый шаблон этой файловой системы слоями. Docker и
Podman — два инструмента делать одно и то же: Docker через демон
с правами root, Podman без демона и умеет rootless. Команды почти
одинаковые, образы и compose-файлы совместимые. Управление из
программы — REST API по unix-сокету или готовая библиотека Python
`docker`; у Podman тот же API плюс свой.

Зачем это человеку с микроконтроллерами: на мини-ПК или старом
ноутбуке-шлюзе живёт стек — Mosquitto, база, Grafana, свой
Python-сервис к ESP32 по RS485. Контейнер ставит каждый сервис
одной командой, обновляет сменой тега и сносит без следов в
системе. Один сервис — честнее пакет Debian и systemd, стек из
трёх и более — compose. Методика навигатора `docker-debian`
разбирает именно шлюз и выбор «контейнер или нативно»; этот модуль
— полный скелет темы и API, без повторения того разбора.

## Карта модуля

| Файл | Что внутри |
|---|---|
| [01-karta-konteynerov.md](01-karta-konteynerov.md) | механизм namespaces/cgroups, образ и слои, Docker против Podman против VM, когда контейнер не нужен |
| [02-obraz-dockerfile.md](02-obraz-dockerfile.md) | Dockerfile копипастом, multi-stage, .dockerignore, теги и digest, multi-arch buildx |
| [03-zapusk-seti-toma.md](03-zapusk-seti-toma.md) | run по флагам, порты, сети, тома, env и секреты, restart, лимиты, устройства /dev для МК |
| [04-compose.md](04-compose.md) | compose.yaml стеком: сервисы, healthcheck, depends_on, .env, обновление и откат |
| [05-api-upravleniya.md](05-api-upravleniya.md) | Engine API REST через сокет, Python docker SDK копипастом, Podman API, события и логи |
| [06-debian-fayly-diagnostika.md](06-debian-fayly-diagnostika.md) | установка на Debian, файлы где крутить, quadlet, диагностика по симптомам, бэкап и чистка |

Примеры в `examples/`: `app.py` — маленький HTTP-сервис,
`Dockerfile` и `compose.yaml` под него с Mosquitto рядом,
`docker_api.py` — управление контейнерами из Python с
`--selftest` без Docker, `check_stack.sh` — проверка стека.

## Три правила, которые держат всю тему

1. Данные живут не в контейнере, а в томе (volume или bind
   mount). Контейнер пересоздают при каждом обновлении, всё
   внутри него пропадает.
2. Доступ к сокету Docker равен root на хосте. Кто может
   запускать контейнеры, тот монтирует `/` хоста и становится
   root. Группа `docker` — не «для удобства», а выдача root.
3. Тег `latest` — не версия. В compose и Dockerfile фиксируют
   тег, а для полной повторяемости — digest
   `образ@sha256:...`. Иначе обновление приедет само и молча.

Подпись скромно: идея Геннадий Веренич, реализация Muse.
