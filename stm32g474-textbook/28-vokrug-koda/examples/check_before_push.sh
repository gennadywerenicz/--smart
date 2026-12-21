#!/bin/bash
# Локальная проверка перед push: то же, что CI, но без ожидания сервера.
# Запуск из папки проекта (где лежат test_*.py): ./check_before_push.sh
# Отсутствующие этапы честно пропускаются с предупреждением, а не
# считаются зелёными. Красный этап останавливает скрипт (set -e).
set -euo pipefail
cd "$(dirname "$0")"

echo "=== Проверка перед push ==="

if [ -f fw/Makefile ]; then
    make -C fw
else
    echo "ПРЕДУПРЕЖДЕНИЕ: нет fw/Makefile, сборка прошивки не проверена"
fi

# Хост-тест логики на C: тот же код, что в прошивке, gcc на ПК.
if [ -f host_test.c ] && command -v gcc >/dev/null; then
    gcc -std=c11 -Wall -Wextra -o /tmp/host_test_$$ host_test.c
    /tmp/host_test_$$
    rm -f /tmp/host_test_$$
fi

# Тесты без железа. pytest есть — через него; нет — прямым запуском,
# тесты модуля 28 так умеют. Hardware-тесты сюда не входят никогда.
if python3 -c "import pytest" 2>/dev/null; then
    python3 -m pytest test_logic.py test_mock.py -q -m "not hardware"
else
    echo "pytest не найден: гоняю тесты прямым запуском"
    python3 test_logic.py
    python3 test_mock.py
fi

python3 -m py_compile budget.py logger.py analyze_log.py \
    check_delivery.py demo_check.py check_docs.py hil_safe.py plot_log.py
python3 budget.py >/dev/null
python3 logger.py --selftest
python3 analyze_log.py log_sample.csv >/dev/null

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
