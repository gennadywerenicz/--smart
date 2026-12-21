#!/bin/sh
# Read-only проверка watchdog и overlay. Ничего не меняет.
set -u
ls -l /dev/watchdog* 2>/dev/null || echo "нет /dev/watchdog (драйвер/DT?)"
grep -E '^(Runtime|Reboot)WatchdogSec' /etc/systemd/system.conf \
  /etc/systemd/system.conf.d/*.conf 2>/dev/null || echo "RuntimeWatchdogSec не задан"
systemctl show -p RuntimeWatchdogUSec 2>/dev/null || true
mount | grep -E '^overlay' || echo "корень не overlay"
df -h / /var/lib 2>/dev/null | tail -n +2
