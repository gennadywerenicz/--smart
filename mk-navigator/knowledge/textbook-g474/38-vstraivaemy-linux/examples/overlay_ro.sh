#!/bin/sh
# Read-only корень через overlayroot. По умолчанию dry-run.
# Применение: sudo ./overlay_ro.sh --run && sudo reboot  (проверь data-раздел!)
set -eu
MODE="${1:---dry-run}"
echo "конфиг /etc/overlayroot.conf будет: overlayroot=\"tmpfs:swap=1,recurse=0\""
echo "текущие монтирования overlay/tmpfs:"
mount | grep -E 'overlay|tmpfs on / ' || echo "  (overlay не включён)"
if [ "$MODE" = "--run" ]; then
  [ "$(id -u)" = 0 ] || { echo "нужен root"; exit 1; }
  apt-get install -y overlayroot
  printf 'overlayroot="tmpfs:swap=1,recurse=0"\n' > /etc/overlayroot.conf
  echo "готово; перезагрузка включит overlay. Данные приложения должны"
  echo "жить на отдельном data-разделе, иначе пропадут (файл 04)."
fi
