#!/bin/sh
# ПЕРИМЕТР v2: установка базы в ~/perimetr-v2, алиас perimetr2.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DST="$HOME/perimetr-v2"
mkdir -p "$DST"
cp -r "$SRC/base" "$SRC/docs" "$SRC/README.md" "$SRC/config.example.json" "$DST/"
cp "$SRC/perimetr2.sh" "$DST/"
chmod +x "$DST/perimetr2.sh"
if [ ! -f "$DST/config.json" ]; then
  cp "$SRC/config.example.json" "$DST/config.json"
  echo "Создан $DST/config.json — впиши камеры и токен бота."
fi
if ! grep -q "alias perimetr2=" "$HOME/.bashrc" 2>/dev/null; then
  echo "alias perimetr2='$DST/perimetr2.sh'" >> "$HOME/.bashrc"
  echo "Алиас perimetr2 прописан в ~/.bashrc"
fi
command -v ffmpeg >/dev/null || echo "ВНИМАНИЕ: нет ffmpeg, поставь: sudo apt install ffmpeg"
echo "Готово. Проверка: perimetr2 check (новый терминал) или $DST/perimetr2.sh check"
