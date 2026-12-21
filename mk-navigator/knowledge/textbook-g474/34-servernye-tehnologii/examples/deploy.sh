#!/bin/sh
# Развёртывание myapp на Debian. По умолчанию --dry-run: печатает план,
# ничего не трогает. --apply выполняет. Запускать на сервере от root
# или через sudo. Идея: Геннадий Веренич, реализация: Muse.
set -eu

MODE="${1:---dry-run}"
SRC="$(dirname "$0")"
DST=/opt/myapp

run() {
    echo "+ $*"
    if [ "$MODE" = "--apply" ]; then
        "$@"
    fi
}

case "$MODE" in
    --dry-run) echo "план (ничего не выполняю):" ;;
    --apply)   echo "выполняю:" ;;
    *) echo "использование: $0 [--dry-run|--apply]" >&2; exit 2 ;;
esac

run mkdir -p "$DST/data"
run cp "$SRC/app.py" "$DST/app.py"
run cp "$SRC/myapp.service" /etc/systemd/system/myapp.service
run cp "$SRC/nginx-site.conf" /etc/nginx/sites-available/myapp
run ln -sf /etc/nginx/sites-available/myapp /etc/nginx/sites-enabled/myapp

# Конфиг сначала проверить, потом применять: битый не должен
# уронить работающий nginx.
run nginx -t
run systemctl daemon-reload
run systemctl enable --now myapp
run systemctl reload nginx

if [ "$MODE" = "--apply" ]; then
    sleep 1
    curl -fsS --max-time 5 http://127.0.0.1:8000/health
    echo
    echo "готово: health отвечает"
else
    echo "+ curl -fsS http://127.0.0.1:8000/health   (проверка после старта)"
fi
