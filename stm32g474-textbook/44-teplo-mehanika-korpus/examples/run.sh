#!/bin/sh
# Проверка примеров модуля: selftest калькулятора + unittest.
set -eu
cd "$(dirname "$0")"
python3 thermal_calc.py --selftest
python3 -m unittest test_thermal_calc -v
