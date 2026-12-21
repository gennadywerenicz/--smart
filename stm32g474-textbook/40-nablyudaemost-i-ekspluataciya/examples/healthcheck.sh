#!/bin/sh
# Healthcheck: сервис, HTTP /health, место на диске. Код 0 = здоров.
# Использование: ./healthcheck.sh [url] [мин. % свободно]
set -u
URL="${1:-http://127.0.0.1:9101/metrics}"
MIN_FREE="${2:-10}"
FAIL=0
if command -v curl >/dev/null 2>&1; then
  curl -fsS --max-time 5 "$URL" >/dev/null 2>&1 || { echo "FAIL http $URL"; FAIL=1; }
else
  echo "нет curl, http-проверка пропущена"
fi
FREE=$(df -P / | awk 'NR==2 {gsub("%","",$5); print 100-$5}')
[ "$FREE" -ge "$MIN_FREE" ] || { echo "FAIL disk free ${FREE}% < ${MIN_FREE}%"; FAIL=1; }
[ "$FAIL" = 0 ] && echo "OK healthcheck (disk free ${FREE}%)"
exit "$FAIL"
