#!/bin/sh
# noutbuk-diagnost: установка в ~/noutbuk-diagnost, алиас nbdiag.
# Рядом с архивом: sh noutbuk-diagnost-install.sh
# Из распакованного архива: sh noutbuk-diagnost/install.sh
set -eu
TARGET="${1:-$HOME/noutbuk-diagnost}"
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
command -v python3 >/dev/null 2>&1 || { echo "Нужен python3: sudo apt install python3"; exit 1; }
if [ -e "$TARGET/main.py" ]; then
  echo "Уже установлено в $TARGET, поверх не ставлю."
elif [ -f "$DIR/noutbuk-diagnost.tar.gz" ]; then
  mkdir -p "$TARGET"
  tar -xzf "$DIR/noutbuk-diagnost.tar.gz" -C "$TARGET" --strip-components=1
elif [ -f "$DIR/main.py" ] && [ "$DIR" != "$TARGET" ]; then
  mkdir -p "$TARGET"
  cp -R "$DIR"/. "$TARGET"/
elif [ "$DIR" = "$TARGET" ]; then
  echo "Программа уже в $TARGET."
else
  echo "Не нашёл ни архив, ни программу рядом со скриптом."; exit 1
fi
BASHRC="$HOME/.bashrc"; touch "$BASHRC"
grep -v "^alias nbdiag=" "$BASHRC" > "$BASHRC.tmp" || true
mv "$BASHRC.tmp" "$BASHRC"
echo "alias nbdiag='python3 $TARGET/main.py'" >> "$BASHRC"
python3 "$TARGET/main.py" list >/dev/null
echo "Готово. В новом терминале: nbdiag"
python3 "$TARGET/main.py" list
