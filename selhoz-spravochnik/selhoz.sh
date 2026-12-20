#!/bin/sh
# Запуск selhoz-spravochnik без алиаса: sh selhoz.sh [команды как у main.py]
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$DIR/main.py" "$@"
