#!/bin/sh
# Установка avto-diagnost в ~/avto-diagnost, алиас avdiag.
# Способ 1: install.sh и avto-diagnost.tar.gz в одной папке -> sh install.sh
# Способ 2: распаковать архив и запустить sh avto-diagnost/install.sh изнутри.
set -eu

TARGET="${1:-$HOME/avto-diagnost}"
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ARCHIVE="$SCRIPT_DIR/avto-diagnost.tar.gz"

echo "avto-diagnost: установка в $TARGET"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Нужен python3. На Debian: sudo apt install python3"
    exit 1
fi

if [ -f "$ARCHIVE" ]; then
    if [ -e "$TARGET/main.py" ]; then
        echo "Папка $TARGET уже установлена, поверх не ставлю, чтобы не затереть работу."
    else
        mkdir -p "$TARGET"
        tar -xzf "$ARCHIVE" -C "$TARGET" --strip-components=1
        echo "Распаковано из архива."
    fi
elif [ -f "$SCRIPT_DIR/main.py" ]; then
    if [ "$SCRIPT_DIR" = "$TARGET" ]; then
        echo "Программа уже в $TARGET."
    elif [ -e "$TARGET/main.py" ]; then
        echo "Папка $TARGET уже установлена, поверх не ставлю."
    else
        mkdir -p "$TARGET"
        cp -R "$SCRIPT_DIR"/. "$TARGET"/
        echo "Скопировано из распакованной папки."
    fi
else
    echo "Не нашёл ни avto-diagnost.tar.gz рядом, ни программу рядом со скриптом."
    exit 1
fi

# Алиас avdiag в ~/.bashrc, без дублей.
BASHRC="$HOME/.bashrc"
ALIAS_LINE="alias avdiag='python3 $TARGET/main.py'"
touch "$BASHRC"
if grep -q "^alias avdiag=" "$BASHRC"; then
    # заменить старую строку алиаса
    grep -v "^alias avdiag=" "$BASHRC" > "$BASHRC.tmp" || true
    mv "$BASHRC.tmp" "$BASHRC"
fi
echo "$ALIAS_LINE" >> "$BASHRC"
echo "Алиас avdiag прописан в ~/.bashrc (в новом терминале: avdiag)."

python3 "$TARGET/main.py" list >/dev/null
echo "Проверка запуска пройдена. Методики:"
python3 "$TARGET/main.py" list
echo "Готово. Запуск: avdiag  (в этом терминале сначала: source ~/.bashrc)"
