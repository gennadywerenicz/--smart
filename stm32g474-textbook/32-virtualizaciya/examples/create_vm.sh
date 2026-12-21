#!/bin/sh
# Создание Debian-гостя в KVM одной командой.
# Использование: ./create_vm.sh ИМЯ ISO [RAM_МБ] [ЯДЕР] [ДИСК_ГБ]
# --dry-run первым аргументом: только показать команду, не выполнять.
set -eu

DRY=0
if [ "${1:-}" = "--dry-run" ]; then
    DRY=1
    shift
fi

NAME="${1:?нужно имя машины}"
ISO="${2:?нужен путь к ISO}"
RAM="${3:-4096}"
CPUS="${4:-2}"
DISK="${5:-20}"

set -- virt-install \
    --name "$NAME" \
    --memory "$RAM" \
    --vcpus "$CPUS" \
    --cpu host-passthrough \
    --disk "size=$DISK,format=qcow2,bus=virtio,discard=unmap" \
    --cdrom "$ISO" \
    --os-variant debian12 \
    --network network=default,model=virtio \
    --graphics spice \
    --boot uefi \
    --noautoconsole

if [ "$DRY" = 1 ]; then
    printf '%s\n' "$*"
else
    [ -f "$ISO" ] || { echo "ISO не найден: $ISO" >&2; exit 1; }
    exec "$@"
fi
