# 02. KVM/QEMU на Debian: установка, virsh, virt-install

## Проверка железа

Нужны VT-x (Intel) или AMD-V (AMD), включённые в BIOS/UEFI.
Проверка копипастом:

```bash
egrep -c '(vmx|svm)' /proc/cpuinfo   # >0 — поддержка есть
ls -l /dev/kvm                       # устройство гипервизора
sudo apt install cpu-checker && kvm-ok
```

`kvm-ok` честно скажет, выключена ли виртуализация в BIOS — самая
частая причина «KVM не работает» на живом железе. Вложенная
виртуализация (VM внутри VM) включается отдельно:
`cat /sys/module/kvm_intel/parameters/nested` (для AMD —
`kvm_amd`); нужна редко, для стендов гипервизоров.

## Установка

```bash
sudo apt update
sudo apt install qemu-system-x86 libvirt-daemon-system \
  libvirt-clients virtinst virt-manager ovmf swtpm
sudo adduser "$USER" libvirt
sudo adduser "$USER" kvm
# перелогиниться, чтобы группы применились
virsh -c qemu:///system list --all
```

`qemu:///system` — машины от root через демон libvirtd, общий пул
дисков в `/var/lib/libvirt/images`. `qemu:///session` — машины от
твоего пользователя, диски в домашнем каталоге, но сеть только
NAT без моста и проброс устройств беднее. Домашний сервер —
system, разовый стенд на ноутбуке — можно session.

virt-manager — графическая оболочка над тем же libvirt: создать
машину мышью, потом посмотреть её XML и повторить скриптом.
Правильный порядок учёбы: сначала virt-manager, чтобы увидеть
все ручки, потом virsh/virt-install, чтобы не зависеть от мыши.

## Создание машины

Linux-гость из ISO, копипастом (подправь пути и размеры):

```bash
virt-install \
  --name debian-test \
  --memory 4096 --vcpus 2 \
  --cpu host-passthrough \
  --disk size=20,format=qcow2,bus=virtio,discard=unmap \
  --cdrom ~/iso/debian-12-amd64-netinst.iso \
  --os-variant debian12 \
  --network network=default,model=virtio \
  --graphics spice \
  --boot uefi
```

Ключевые ручки: `--cpu host-passthrough` отдаёт гостю реальную
модель процессора со всеми флагами (быстро, но живую миграцию на
другой процессор ломает); `bus=virtio` и `model=virtio` — быстрые
диск и сеть; `discard=unmap` возвращает освобождённое место
хосту; `--boot uefi` берёт OVMF из пакета ovmf.

Готовый облачный образ без установщика — быстрее для стендов:
скачать qcow2 Debian cloud, `virt-install --import` плюс
cloud-init ISO с пользователем и ключом SSH (`cloud-localds` из
пакета cloud-image-utils). Так стенд поднимается за минуту и
сносится без сожалений.

## Управление virsh

```bash
virsh list --all                 # все машины и состояния
virsh start debian-test
virsh shutdown debian-test       # корректно, через ACPI
virsh destroy debian-test        # жёстко, как выдернуть шнур
virsh reboot debian-test
virsh autostart debian-test      # старт при загрузке хоста
virsh console debian-test        # серийная консоль, выход Ctrl+]
virsh dominfo debian-test        # память, ядра, состояние
virsh domifaddr debian-test      # IP гостя, если агент/аренда есть
virsh edit debian-test           # XML машины в редакторе
virsh dumpxml debian-test > debian-test.xml   # бэкап описания
virsh undefine debian-test --remove-all-storage  # снести с дисками
```

`shutdown` против `destroy`: первое просит гостя выключиться,
второе рубит питание. destroy — только когда гость завис;
файловая система гостя после него как после отключения света.

## Диски qemu-img

```bash
qemu-img create -f qcow2 disk.qcow2 20G
qemu-img info disk.qcow2
qemu-img check disk.qcow2
qemu-img resize disk.qcow2 +10G        # потом расширить ФС в госте
qemu-img convert -O vmdk disk.qcow2 disk.vmdk   # в формат VMware
qemu-img convert -O qcow2 disk.vmdk disk.qcow2  # и обратно
```

qcow2 — родной формат: тонкое выделение (файл растёт по мере
записи), снимки внутри файла, цепочки backing file. raw — сырой
образ, быстрее на проценты, снимков не умеет, место занимает
сразу целиком. Дома qcow2 почти всегда правильный ответ.

## Windows-гость

Три вещи, без которых Windows в KVM грустная:

1. Драйверы virtio-win: ISO с fedorapeople.org, при установке
   подсунуть драйвер диска (viostor), иначе установщик диск
   virtio не увидит; после установки — остальные драйверы и
   QEMU guest agent.
2. Windows 11 требует TPM 2.0 и Secure Boot: пакет swtpm даёт
   виртуальный TPM, OVMF с Secure Boot — `--boot uefi` плюс
   в XML `<tpm model='tpm-crb'>`. virt-manager ставит это сам
   при выборе Windows 11.
3. Графика: spice + QXL или virtio-gpu для стола; игры и CAD —
   только проброс настоящей видеокарты (файл 05).

Guest agent (`qemu-guest-agent` в госте) даёт хосту IP гостя,
корректное выключение и заморозку ФС перед снимком. Ставить
всегда, и в Linux, и в Windows.

## Эмуляция чужой архитектуры

QEMU без KVM: `qemu-system-arm`, `qemu-system-riscv32`,
`qemu-arm` для отдельных программ. Для прошивок STM32 честнее
Renode: моделирует периферию, UART, GPIO, умеет тесты в CI.
Граница честная: эмулятор проверяет логику и протоколы, реальные
помехи, питание, дребезг и тайминги железа он не покажет — как и
симуляторы из разговоров про Renode/QEMU/Wokwi.

## API

libvirt — библиотека с API на C и биндингами Python
(`python3-libvirt`), Go, Rust. Всё, что умеет virsh, умеет API:
создать, стартовать, снимок, статистика. Пример обёртки над
virsh без библиотеки — `examples/vm_tool.py`; когда скриптов
станет много, переходить на libvirt API, а не парсить вывод.
