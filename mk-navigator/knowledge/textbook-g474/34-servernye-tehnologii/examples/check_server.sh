#!/bin/sh
# Read-only проверка сервера: ничего не меняет, только смотрит.
# Использование: sh check_server.sh [имя-сервиса] [url-health]
# Идея: Геннадий Веренич, реализация: Muse.
set -u

SVC="${1:-myapp}"
HEALTH="${2:-http://127.0.0.1:8000/health}"

echo "== время и аптайм =="
date; uptime
echo "== диск и память =="
df -h / /var 2>/dev/null | sort -u
free -h | head -2
echo "== упавшие сервисы =="
systemctl list-units --failed --no-legend 2>/dev/null || echo "systemctl недоступен"
echo "== сервис $SVC =="
systemctl is-enabled "$SVC" 2>/dev/null || echo "не найден/не enable"
systemctl is-active "$SVC" 2>/dev/null || echo "не активен"
echo "== кто слушает 80/443/8000 =="
ss -tln 2>/dev/null | grep -E ':(80|443|8000)\b' || echo "никто из них не слушает"
echo "== health =="
curl -fsS --max-time 5 "$HEALTH" && echo || echo "health НЕ отвечает: $HEALTH"
echo "== journal: размер =="
journalctl --disk-usage 2>/dev/null || echo "journalctl недоступен"
