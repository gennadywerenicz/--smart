#!/bin/sh
# Read-only проверка живой системы: база, время, диск, heartbeat.
# Ничего не меняет. Использование: BASE_URL=http://127.0.0.1:8000 ./check_system.sh
set -u
BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

echo "== время этой машины (база и узлы сверяются с ней) =="
date -u '+UTC %Y-%m-%d %H:%M:%S'
if command -v timedatectl >/dev/null 2>&1; then
    timedatectl | grep -E 'synchronized|NTP' || true
fi

echo "== база отвечает? =="
if command -v curl >/dev/null 2>&1; then
    curl -fsS -m 5 "$BASE_URL/health" && echo || echo "НЕТ ОТВЕТА от $BASE_URL/health"
else
    echo "curl не найден, пропускаю проверку HTTP"
fi

echo "== диск под хранилищем/архивом =="
df -h . | tail -n 1

echo "== кто слушает порты (база должна быть на localhost за прокси, модуль 34) =="
if command -v ss >/dev/null 2>&1; then
    ss -tln | head -n 20
else
    echo "ss не найден"
fi
echo "готово (только чтение, ничего не изменено)"
