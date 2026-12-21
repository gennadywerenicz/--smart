#!/bin/sh
# Проверка стека из compose.yaml: сервисы живы, health зелёный,
# порты слушают только localhost. Запуск из папки examples.
set -eu
cd "$(dirname "$0")"

echo "== compose ps =="
docker compose ps

echo "== app health =="
curl -fsS http://127.0.0.1:8080/health && echo

echo "== порты только localhost =="
ss -tln | grep -E ':(1883|8080) ' || true

echo "== счётчик переживает пересоздание: значение до =="
curl -fsS http://127.0.0.1:8080/
