#!/bin/sh
# Запись RTSP сегментами без перекодирования (ffmpeg -c copy).
# По умолчанию DRY-RUN: печатает команду и ничего не пишет.
# Реальная запись: ./record.sh --url 'rtsp://...' --out DIR --write
# Идея: Геннадий Веренич · Реализация: Muse
set -eu
URL=""
OUT="."
SEGMENT=300
SECONDS_LIMIT=""
WRITE=0
while [ $# -gt 0 ]; do
    case "$1" in
        --url) URL="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --segment) SEGMENT="$2"; shift 2 ;;
        --seconds) SECONDS_LIMIT="$2"; shift 2 ;;
        --write) WRITE=1; shift ;;
        *) echo "неизвестный аргумент: $1" >&2; exit 2 ;;
    esac
done
if [ -z "$URL" ]; then
    echo "нужен --url 'rtsp://user:pass@IP:554/stream1'" >&2
    exit 2
fi
# пароль из URL в печать не светим
SAFE_URL=$(printf '%s' "$URL" | sed 's#://[^@]*@#://***@#')
echo "камера: $SAFE_URL"
echo "сегменты: $OUT/cam-%Y%m%d-%H%M%S.mkv по ${SEGMENT}с, кодек copy"
if [ "$WRITE" -ne 1 ]; then
    echo "DRY-RUN: ничего не пишу. Для записи добавь --write"
    echo "команда: ffmpeg -rtsp_transport tcp -i '$SAFE_URL' -c copy -f segment -segment_time $SEGMENT -reset_timestamps 1 -strftime 1 '$OUT/cam-%Y%m%d-%H%M%S.mkv'"
    exit 0
fi
mkdir -p "$OUT"
if [ -n "$SECONDS_LIMIT" ]; then
    exec ffmpeg -hide_banner -rtsp_transport tcp -i "$URL" \
        -t "$SECONDS_LIMIT" -c copy -f segment \
        -segment_time "$SEGMENT" -reset_timestamps 1 -strftime 1 "$OUT/cam-%Y%m%d-%H%M%S.mkv"
else
    exec ffmpeg -hide_banner -rtsp_transport tcp -i "$URL" \
        -c copy -f segment -segment_time "$SEGMENT" \
        -reset_timestamps 1 -strftime 1 "$OUT/cam-%Y%m%d-%H%M%S.mkv"
fi
