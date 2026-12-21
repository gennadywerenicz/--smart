#!/bin/sh
# Read-only проверка RTSP-потока: кодек, разрешение, fps, битрейт.
# Использование: ./probe_stream.sh 'rtsp://user:pass@IP:554/stream1'
# Ничего не пишет и не меняет.
# Идея: Геннадий Веренич · Реализация: Muse
set -eu
if [ $# -ne 1 ]; then
    echo "использование: $0 'rtsp://user:pass@IP:554/stream1'" >&2
    exit 2
fi
if ! command -v ffprobe >/dev/null 2>&1; then
    echo "ffprobe не найден (пакет ffmpeg)" >&2
    exit 1
fi
SAFE_URL=$(printf '%s' "$1" | sed 's#://[^@]*@#://***@#')
echo "поток: $SAFE_URL"
ffprobe -v error -rtsp_transport tcp \
    -show_entries stream=codec_name,width,height,r_frame_rate,bit_rate \
    -of default=noprint_wrappers=1 "$1"
echo "готово (только чтение)"
