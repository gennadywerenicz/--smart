#!/bin/sh
# Грубый поиск секретов в дереве файлов. Read-only.
# Использование: ./secrets_scan.sh [папка]   (код 1 = что-то нашлось)
set -u
DIR="${1:-.}"
FOUND=0
for pat in 'BEGIN.*PRIVATE KEY' 'password[[:space:]]*=' 'api[_-]?key[[:space:]]*=' \
           'token[[:space:]]*=' 'AKIA[0-9A-Z]{16}'; do
  if grep -RInE --exclude-dir=.git "$pat" "$DIR" 2>/dev/null; then FOUND=1; fi
done
[ "$FOUND" = 0 ] && echo "secrets_scan: чисто (грубая проверка, не гарантия)"
exit "$FOUND"
