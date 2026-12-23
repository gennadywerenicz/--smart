#!/bin/sh
# Установка selhoz-spravochnik в ~/selhoz-spravochnik, алиас selhoz.
# Способ 1: install.sh и selhoz-spravochnik.tar.gz в одной папке -> sh install.sh
# Способ 2: распаковать архив и запустить sh selhoz-spravochnik/install.sh изнутри.
set -eu

TARGET="${1:-$HOME/selhoz-spravochnik}"
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ARCHIVE="$SCRIPT_DIR/selhoz-spravochnik.tar.gz"

echo "selhoz-spravochnik: установка в $TARGET"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Нужен python3. На Debian: sudo apt install python3"
    exit 1
fi

if [ -f "$ARCHIVE" ]; then
    if [ -e "$TARGET/main.py" ]; then
        echo "Папка $TARGET уже установлена, поверх не ставлю, чтобы не затереть журнал."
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
    echo "Не нашёл ни selhoz-spravochnik.tar.gz рядом, ни программу рядом со скриптом."
    exit 1
fi

BASHRC="$HOME/.bashrc"
touch "$BASHRC"
for NAME in selhoz selhoz-ask selhoz-bot; do
    if grep -q "^alias $NAME=" "$BASHRC"; then
        grep -v "^alias $NAME=" "$BASHRC" > "$BASHRC.tmp" || true
        mv "$BASHRC.tmp" "$BASHRC"
    fi
done
echo "alias selhoz='python3 $TARGET/main.py'" >> "$BASHRC"
echo "alias selhoz-ask='python3 $TARGET/ask.py'" >> "$BASHRC"
echo "alias selhoz-bot='python3 $TARGET/bot_main.py'" >> "$BASHRC"
echo "Алиасы selhoz, selhoz-ask и selhoz-bot прописаны в ~/.bashrc."

python3 "$TARGET/main.py" list >/dev/null
echo "Проверка запуска пройдена."
python3 "$TARGET/build_db.py"
echo "Готово. Меню: selhoz  Вопрос модели: selhoz-ask \"сколько сена ест лошадь\""
echo "(в этом терминале сначала: source ~/.bashrc)"
