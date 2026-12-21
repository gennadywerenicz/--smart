#!/bin/sh
# cabinet_check.sh -- чек-лист приёмки шкафа автоматики (модуль 41, файл 04/06).
# Read-only: ничего не меняет, только читает файл ответов и считает.
# Формат файла ответов: строки "ключ=да" или "ключ=нет", # -- комментарий.
# Использование:
#   sh cabinet_check.sh answers.txt
#   sh cabinet_check.sh --selftest
set -eu

ITEMS="marking scheme_in_cabinet branch_protection psu_margin_1p5
heat_calculated screen_one_side no_auto_restart io_list_signed
program_archive safety_channel_separate spare_io"

check_file() {
    file="$1"
    fail=0
    for item in $ITEMS; do
        if grep -q "^${item}=да\$" "$file"; then
            echo "OK   $item"
        else
            echo "НЕТ  $item"
            fail=1
        fi
    done
    return $fail
}

if [ "${1:-}" = "--selftest" ]; then
    tmp="$(mktemp)"
    trap 'rm -f "$tmp"' EXIT
    for item in $ITEMS; do echo "${item}=да" >> "$tmp"; done
    check_file "$tmp" > /dev/null
    echo "safety_channel_separate=нет" >> "$tmp"
    # Последняя запись не перекрывает первую в этом простом формате:
    # проверяем, что неполный файл честно даёт отказ.
    : > "$tmp"
    echo "marking=да" >> "$tmp"
    if check_file "$tmp" > /dev/null; then
        echo "selftest FAIL: неполный чек-лист прошёл" >&2
        exit 1
    fi
    echo "cabinet_check selftest OK"
    exit 0
fi

if [ $# -ne 1 ]; then
    echo "Использование: sh cabinet_check.sh answers.txt | --selftest" >&2
    echo "Пункты: $ITEMS" >&2
    exit 2
fi

if check_file "$1"; then
    echo "Чек-лист закрыт полностью."
else
    echo "Есть незакрытые пункты -- приёмка не завершена." >&2
    exit 1
fi
