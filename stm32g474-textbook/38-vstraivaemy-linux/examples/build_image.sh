#!/bin/sh
# Сборка rootfs Debian через mmdebstrap. По умолчанию --dry-run: только печать.
# Реальная сборка: ./build_image.sh --run   (нужны mmdebstrap, сеть, место)
set -eu
MODE="${1:---dry-run}"
ARCH="${ARCH:-amd64}"          # arm64 для Pi/ARM, тогда нужен qemu-user-static
SUITE="${SUITE:-bookworm}"
OUT="${OUT:-rootfs.tar}"
PKGS="systemd-sysv,openssh-server,python3,ca-certificates,overlayroot,watchdog"
run() { echo "+ $*"; if [ "$MODE" = "--run" ]; then "$@"; fi; }
run mmdebstrap --arch="$ARCH" --variant=minbase --components=main \
  --include="$PKGS" "$SUITE" "$OUT"
echo "дальше вручную: разметка носителя, ядро/загрузчик под плату,"
echo "пользователь+SSH-ключ, myapp.service, data-раздел (файлы 02,04,05)"
