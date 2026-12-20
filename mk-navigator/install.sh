#!/bin/sh
# Установка mk-navigator в ~/mk-navigator, алиас mknav.
# Запуск из папки программы: sh install.sh
set -eu
TARGET="${1:-$HOME/mk-navigator}"
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
echo "mk-navigator: установка в $TARGET"
if ! command -v python3 >/dev/null 2>&1; then
    echo "Нужен python3. На Debian: sudo apt install python3"
    exit 1
fi
if [ "$SCRIPT_DIR" = "$TARGET" ]; then
    echo "Программа уже в $TARGET."
elif [ -e "$TARGET/main.py" ]; then
    echo "Папка $TARGET уже установлена, поверх не ставлю, чтобы не затереть журнал и базу."
    echo "Для обновления скопируй methods/ и knowledge/ вручную, потом python3 build_db.py"
else
    mkdir -p "$TARGET"
    cp -R "$SCRIPT_DIR"/. "$TARGET"/
    echo "Скопировано."
fi
BASHRC="$HOME/.bashrc"
touch "$BASHRC"
if grep -q "^alias mknav=" "$BASHRC"; then
    grep -v "^alias mknav=" "$BASHRC" > "$BASHRC.tmp" || true
    mv "$BASHRC.tmp" "$BASHRC"
fi
echo "alias mknav='python3 $TARGET/main.py'" >> "$BASHRC"
echo "Готово. Открой новый терминал и набери: mknav"
echo "Для импорта PDF-мануалов поставь: sudo apt install poppler-utils"
