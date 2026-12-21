#!/bin/sh
# check_storage.sh — только читает: диски, разделы, монтирования, место,
# inode, RAID, LVM, LUKS, загрузка UEFI. Ничего не меняет и не чинит.
# Идея: Геннадий Веренич · Реализация: Muse
set -u

echo "== Диски и разделы (lsblk) =="
lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,MODEL 2>/dev/null || lsblk
echo
echo "== UUID разделов (blkid; без root может быть пусто) =="
blkid 2>/dev/null || echo "blkid без root не отдал данные — запусти через sudo"
echo
echo "== Место и inode =="
df -hT -x tmpfs -x devtmpfs 2>/dev/null
df -i -x tmpfs -x devtmpfs 2>/dev/null
echo
echo "== RAID (mdadm) =="
if [ -r /proc/mdstat ] && grep -q '^md' /proc/mdstat; then
  cat /proc/mdstat
else
  echo "md-RAID не найден"
fi
echo
echo "== LVM =="
if command -v vgs >/dev/null 2>&1; then
  vgs 2>/dev/null; lvs 2>/dev/null
else
  echo "lvm2 не установлен"
fi
echo
echo "== Шифрование (LUKS в стеке устройств) =="
lsblk -o NAME,TYPE,FSTYPE 2>/dev/null | grep -i crypt || echo "crypt-устройств не видно"
echo
echo "== Загрузка: UEFI или BIOS =="
if [ -d /sys/firmware/efi ]; then
  echo "UEFI. Записи загрузки:"
  efibootmgr 2>/dev/null || echo "efibootmgr нет или нужен root"
else
  echo "BIOS/legacy (или контейнер без доступа к прошивке)"
fi
echo
echo "== SMART: список дисков для ручной проверки =="
echo "smartctl -H /dev/ИМЯ   # здоровье; -a — всё; nvme: nvme smart-log /dev/nvme0"
lsblk -dno NAME,TYPE 2>/dev/null | awk '$2=="disk"{print "  /dev/"$1}'
