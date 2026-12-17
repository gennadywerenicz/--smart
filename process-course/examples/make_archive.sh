#!/bin/bash
# Сборка архива версии проекта: archive/<версия>/ со схемой, платой,
# Gerber, прошивкой, BOM, README и контрольными суммами.
# Использование: ./make_archive.sh v1.0 [корень-проекта]
# Существующий архив не перезаписывается.
set -euo pipefail

VERSION="${1:?укажи версию, например v1.0}"
SRC="${2:-.}"
ARCHIVE="$SRC/archive/$VERSION"

if [ -e "$ARCHIVE" ]; then
    echo "ОШИБКА: $ARCHIVE уже существует, не перезаписываю" >&2
    exit 1
fi

required=(
    "$SRC/README.md"
    "$SRC/bom.csv"
    "$SRC/fw/build/fw.bin"
)
for f in "${required[@]}"; do
    if [ ! -f "$f" ]; then
        echo "ОШИБКА: нет обязательного файла $f" >&2
        exit 1
    fi
done
if ! compgen -G "$SRC/hw/*.kicad_sch" >/dev/null; then
    echo "ОШИБКА: нет схемы $SRC/hw/*.kicad_sch" >&2
    exit 1
fi
if [ ! -d "$SRC/gerber" ] || [ -z "$(ls -A "$SRC/gerber")" ]; then
    echo "ОШИБКА: нет Gerber в $SRC/gerber (сначала build_pcb.py)" >&2
    exit 1
fi

mkdir -p "$ARCHIVE/hw" "$ARCHIVE/gerber" "$ARCHIVE/release"
cp "$SRC/README.md" "$SRC/bom.csv" "$ARCHIVE/"
cp "$SRC"/hw/*.kicad_sch "$ARCHIVE/hw/"
cp "$SRC"/hw/*.kicad_pcb "$ARCHIVE/hw/" 2>/dev/null || \
    echo "ПРЕДУПРЕЖДЕНИЕ: нет .kicad_pcb"
cp -r "$SRC/gerber/." "$ARCHIVE/gerber/"
cp "$SRC/fw/build/fw.bin" "$ARCHIVE/release/"
for opt in LICENSE VERSION; do
    if [ -f "$SRC/$opt" ]; then
        cp "$SRC/$opt" "$ARCHIVE/"
    else
        echo "ПРЕДУПРЕЖДЕНИЕ: нет $opt"
    fi
done
echo "$VERSION" > "$ARCHIVE/VERSION"

# Контрольные суммы всех файлов архива, относительные пути.
(
    cd "$ARCHIVE"
    find . -type f ! -name SHA256SUMS -print0 | sort -z | \
        xargs -0 sha256sum > SHA256SUMS
)

echo "Архив готов: $ARCHIVE"
find "$ARCHIVE" -type f | sort
echo "Проверка: python3 check_delivery.py $ARCHIVE"
echo "Затем распаковать в чистую папку и собрать только по README."
