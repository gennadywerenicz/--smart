# 03. VirtualBox, VMware, Hyper-V, Xen

## VirtualBox

Настольный гипервизор Oracle, открытый (GPL), хосты Windows,
Linux, macOS. Сильная сторона — окно гостя: общие папки,
двусторонний буфер обмена, drag-and-drop, снимки одной кнопкой,
3D-ускорение стола. На Linux-хосте медленнее KVM и ставит свой
модуль ядра, который ломается при обновлениях ядра чаще, чем
хотелось бы; на Windows-хосте — разумный выбор по умолчанию.

Установка на Debian: пакет `virtualbox` в contrib, либо
репозиторий Oracle. Extension Pack (USB 2.0/3.0, RDP, шифрование
дисков) — отдельная лицензия PUEL: дома и для личного пользования
бесплатно, в организации — платно. Это ловушка для фирмы, не для
дома; знай её до того, как поставишь на рабочие машины.

Guest Additions в госте обязательны: видео, общие папки, буфер,
синхронизация времени. Без них гость как чужой.

Управление из командной строки — VBoxManage, всё то же, что
мышью:

```bash
VBoxManage list vms
VBoxManage list runningvms
VBoxManage createvm --name test --ostype Debian_64 --register
VBoxManage modifyvm test --memory 4096 --cpus 2 \
  --nic1 nat --usb on
VBoxManage storagectl test --name SATA --add sata
VBoxManage createmedium disk --filename ~/VMs/test.vdi --size 20480
VBoxManage storageattach test --storagectl SATA --port 0 \
  --type hdd --medium ~/VMs/test.vdi
VBoxManage startvm test --type headless   # без окна
VBoxManage controlvm test acpipowerbutton # корректное выключение
VBoxManage snapshot test take clean       # снимок
VBoxManage snapshot test restore clean    # откат
VBoxManage export test -o test.ova        # переносимый архив
VBoxManage import test.ova
```

Формат диска родной VDI; VMDK и VHD тоже умеет, что удобно для
обмена с VMware. OVA/OVF — переносимый архив машины целиком,
понятный VirtualBox, VMware и облакам.

## VMware

Workstation Pro — настольный гипервизор Broadcom (бывший VMware),
хосты Windows и Linux. С 2024 года Workstation Pro бесплатен и
для личного, и для коммерческого использования, но условия
Broadcom уже менял и может ещё; проверяй лицензию на дату
установки, а не по памяти. Сильные стороны: зрелая графика,
USB, сеть, формат VMDK как отраслевой стандарт. Слабая: закрытый,
тяжёлый, на Linux модули ядра собираются при обновлениях.

Описание машины — текстовый файл `.vmx`, диски — `.vmdk`.
Управление из скриптов — `vmrun`:

```bash
vmrun list
vmrun start ~/vmware/test/test.vmx nogui
vmrun stop ~/vmware/test/test.vmx soft    # корректно
vmrun snapshot ~/vmware/test/test.vmx clean
vmrun revertToSnapshot ~/vmware/test/test.vmx clean
vmrun -T ws -gu user -gp pass runProgramInGuest \
  ~/vmware/test/test.vmx /bin/true
```

VMware Tools в госте — аналог Guest Additions, ставить всегда.
ESXi — тип 1 для серверов, vSphere — управление кластером;
дома ESXi ставят ради учёбы под корпоративную среду, железо он
любит из списка совместимости, обычный домашний ПК может не
завестись по сетевой карте или контроллеру диска.

## Hyper-V и Xen коротко

Hyper-V — гипервизор Microsoft: роль Windows Server и Windows
Pro, на нём же живёт WSL2. Если хост Windows и нужна интеграция
с экосистемой Microsoft — он; проброс USB в гостя у него бедный,
для программаторов неудобно. Xen — старый серверный гипервизор,
на нём построена Qubes OS (изоляция приложений по машинам).
Дома Xen почти не ставят; знать имя и нишу достаточно.

## Выбор между настольными

| Ситуация | Выбор |
|---|---|
| Хост Debian, машины скриптуются/живут долго | KVM/libvirt |
| Хост Windows, одна-две машины руками | VirtualBox или VMware |
| Нужен VMDK/OVA для обмена с фирмой | VMware или VirtualBox export |
| Учёба под корпоративный ЦОД | ESXi / Proxmox |
| Изоляция приложений на ноутбуке | Qubes OS (Xen) |

Главное: формат диска и описание машины переносить между
гипервизорами можно (qemu-img convert, OVA), но снимки, проброс
устройств и драйверы гостя при переезде не сохраняются. Выбирай
гипервизор под хост и задачу, а не по привычке с прошлой машины.
