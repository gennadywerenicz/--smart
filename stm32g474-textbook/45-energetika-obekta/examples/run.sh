#!/bin/sh
# Проверка примеров модуля: selftest калькулятора + unittest.
set -eu
cd "$(dirname "$0")"
python3 energy_calc.py --selftest
python3 -m unittest test_energy_calc -v
