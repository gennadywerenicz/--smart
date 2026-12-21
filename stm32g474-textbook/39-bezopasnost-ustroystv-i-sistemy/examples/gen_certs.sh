#!/bin/sh
# Свой CA + сертификат сервера + устройства через openssl.
# По умолчанию dry-run. Реально: ./gen_certs.sh --run [папка]
# Приватный ключ CA хранить офлайн, не на сервере брокера (файл 03).
set -eu
MODE="${1:---dry-run}"; DIR="${2:-certs-demo}"
run() { echo "+ $*"; if [ "$MODE" = "--run" ]; then "$@"; fi; }
run mkdir -p "$DIR"
run openssl ecparam -genkey -name prime256v1 -noout -out "$DIR/ca.key"
run openssl req -new -x509 -key "$DIR/ca.key" -out "$DIR/ca.crt" \
  -days 3650 -subj "/CN=My Device CA"
for name in server SN-001; do
  run openssl ecparam -genkey -name prime256v1 -noout -out "$DIR/$name.key"
  run openssl req -new -key "$DIR/$name.key" -out "$DIR/$name.csr" \
    -subj "/CN=$name"
  run openssl x509 -req -in "$DIR/$name.csr" -CA "$DIR/ca.crt" \
    -CAkey "$DIR/ca.key" -CAcreateserial -out "$DIR/$name.crt" -days 1095
done
echo "проверка: openssl verify -CAfile $DIR/ca.crt $DIR/SN-001.crt"
