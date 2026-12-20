#!/bin/sh
# Запуск базы ПЕРИМЕТР v2 без алиаса.
DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHONPATH="$DIR/base" exec python3 -m perimetr2.main "$@"
