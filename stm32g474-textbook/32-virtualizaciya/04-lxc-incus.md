# 04. LXC и Incus: системный контейнер

## Что это

LXC — целая Linux-система (свой init, свои службы, свой root)
поверх ядра хоста. От Docker отличается назначением: Docker
упаковывает один сервис и пересоздаёт контейнер при обновлении,
LXC изображает маленькую машину, которая живёт годами и
обновляется изнутри apt-ом. От VM отличается отсутствием своего
ядра: старт за секунды, памяти почти не ест, но только Linux и
изоляция слабее — дыра в ядре хоста общая на всех.

Incus — современный инструмент поверх LXC: образы, профили,
сеть, снимки, REST API, умеет и VM через QEMU. История: LXD
делала Canonical, в 2023 сообщество ушло в форк Incus. На Debian
Incus ставится из репозитория Zabbly (мейнтейнер проекта) или
пакетом, где есть; LXD на Debian честно не живёт, он snap-история
Ubuntu. Голый LXC есть в Debian из коробки.

## Голый LXC копипастом

```bash
sudo apt install lxc lxc-templates bridge-utils
sudo lxc-create -n test -t download -- -d debian -r bookworm -a amd64
sudo lxc-start -n test
sudo lxc-attach -n test -- bash
sudo lxc-ls -f
sudo lxc-stop -n test
sudo lxc-destroy -n test
```

Конфиг машины — `/var/lib/lxc/test/config`, rootfs рядом.
Непривилегированный контейнер (root внутри — обычный пользователь
снаружи, через uid mapping в `/etc/subuid` и `/etc/subgid`) —
правильный режим по умолчанию: побег из такого контейнера даёт
права обычного юзера, а не root хоста. Привилегированный LXC —
изоляция скорее организационная, чем защитная; для недоверенного
кода только VM.

## Incus копипастом

```bash
# установка по инструкции проекта для Debian, затем:
sudo incus admin init          # вопросы про сеть и хранилище
incus launch images:debian/12 test
incus list
incus exec test -- bash
incus stop test
incus snapshot create test clean
incus snapshot restore test clean
incus delete test
incus launch images:debian/12 vmtest --vm   # та же команда, но VM
```

Профиль в Incus — набор настроек (сеть, диск, лимиты,
устройства), применяемый к машинам пачкой. Устройства пробрасывают
профилем или командой:

```bash
incus config device add test serial unix-char \
  source=/dev/ttyUSB0 path=/dev/ttyUSB0
incus config set test limits.memory 2GiB
incus config set test limits.cpu 2
```

REST API Incus — полноценный: всё, что умеет CLI, умеет API по
HTTPS с клиентским сертификатом. Для домашней автоматизации это
удобнее парсинга вывода, как libvirt API против virsh.

## Когда LXC/Incus, а когда нет

- Много Linux-стендов и сервисов, которым нужна «машина», а не
  один процесс: LXC/Incus.
- Сервис один и пересоздаётся обновлением: Docker/Podman,
  модуль 31.
- Чужая ОС, недоверенный код, своё ядро, проброс GPU: VM.
- Периметр на мини-ПК: база и сервисы в LXC или контейнерах,
  камеры и запись — честно оценить, что изоляция там
  организационная; недоверенная сеть камер отделяется сетью
  (модуль сети и Периметр v2), а не надеждой на контейнер.

Proxmox VE внутри — тот же KVM плюс LXC, только с веб-интерфейсом,
кластером и бэкапом PBS. Если домашний сервер вырос до «машин
много и они важны», Proxmox закрывает это одним продуктом;
если сервер уже настроенный Debian, Incus добавляет то же без
переустановки системы.
