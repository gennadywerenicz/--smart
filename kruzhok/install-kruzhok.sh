#!/bin/bash
# Установка минимального набора софта кружка на Debian 12.
# WhatsApp блокирует скрипты, поэтому файл называется .sh.txt.
# Использование:
#   cp install-kruzhok.sh.txt install-kruzhok.sh
#   chmod +x install-kruzhok.sh
#   ./install-kruzhok.sh
# Скрипт ставит ТОЛЬКО пакеты из официального репозитория Debian.
# STM32CubeIDE/CubeProgrammer (сайт ST, регистрация) и VS Code/VSCodium
# (свои репозитории) ставятся вручную отдельно, здесь их нет сознательно.
set -euo pipefail

if [ ! -r /etc/os-release ]; then
  echo "Не нашёл /etc/os-release, это не Debian. Стоп." >&2
  exit 1
fi
. /etc/os-release
if [ "${ID:-}" != "debian" ]; then
  echo "Это не Debian (ID=${ID:-?}). Скрипт рассчитан на Debian 12. Стоп." >&2
  exit 1
fi
echo "Система: $PRETTY_NAME"

PACKAGES=(
  git build-essential make cmake ninja-build
  gcc-arm-none-eabi binutils-arm-none-eabi gdb-multiarch
  openocd stlink-tools dfu-util
  picocom tio minicom can-utils
  python3 python3-venv pipx python3-matplotlib python3-serial
  mc htop nano
)

# Полный набор ведущего: раскомментировать при необходимости.
# PACKAGES+=(kicad pulseview sigrok-cli wireshark doxygen libreoffice)

sudo apt update
sudo apt install -y "${PACKAGES[@]}"

# Доступ к UART и USB-устройствам без root.
sudo usermod -aG dialout,plugdev "$USER"
echo "Добавлен в группы dialout и plugdev. Выйди и зайди заново, проверь: id"

echo
echo "Проверка версий:"
git --version
arm-none-eabi-gcc --version | head -1
openocd --version 2>&1 | head -1 || true
python3 --version
tio --version || true
echo "Готово. Редактор (VS Code/VSCodium) и софт ST ставятся вручную."
