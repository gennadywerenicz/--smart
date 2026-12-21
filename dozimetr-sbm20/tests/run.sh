#!/bin/sh
# Хост-тесты ядра дозиметра. Идея: Геннадий Веренич · Реализация: Muse
set -e
cd "$(dirname "$0")/.."
gcc -Wall -Wextra -O2 -Icommon tests/test_dozimetr.c common/dozimetr.c -lm -o /tmp/test_dozimetr
/tmp/test_dozimetr
