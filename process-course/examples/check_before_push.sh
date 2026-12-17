#!/bin/bash
# Локальная проверка перед push: то же, что CI, но без ожидания сервера.
# Команды подстраивают под проект; отсутствующие этапы честно пропускаются
# с предупреждением, а не считаются зелёными.
set -euo pipefail

echo "=== Проверка перед push ==="

if [ -f fw/Makefile ]; then
    make -C fw
else
    echo "ПРЕДУПРЕЖДЕНИЕ: нет fw/Makefile, сборка прошивки не проверена"
fi

if command -v python3 >/dev/null && [ -f test_logic.py ]; then
    python3 -m pytest test_logic.py -q -m "not hardware"
else
    echo "ПРЕДУПРЕЖДЕНИЕ: нет test_logic.py, тесты логики не запущены"
fi

if [ -f bom.csv ] && [ -f check_bom.py ]; then
    python3 check_bom.py bom.csv
fi

# Секреты в staged-изменениях: грубая проверка, не замена чтению diff.
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    if git diff --cached | grep -Eiq '(api[_-]?key|password|secret|token)[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"']+'; then
        echo "ОШИБКА: в staged-изменениях похоже на секрет. Не пушить, проверить diff." >&2
        exit 1
    fi
    git status --short
fi

echo "Локальные проверки пройдены. Красный CI всё равно не сливаем."
