# 33. Хранение данных, память, файловые системы и загрузчики

Короткий ответ: данные живут стеком. Внизу физика — ячейки NAND,
магнитные пластины, конденсаторы DRAM. Над ней устройство и
интерфейс, таблица разделов, иногда RAID, LVM и шифрование, затем
файловая система и только сверху файлы. Загрузка — обратный путь:
прошивка UEFI находит загрузчик на ESP-разделе, загрузчик грузит
ядро и initramfs, initramfs открывает шифрование и LVM, монтирует
корень и отдаёт управление systemd. Поломка почти всегда на одном
уровне стека, и чинится она инструментами этого уровня, а не
переустановкой всего.

Модуль закрывает хранение целиком: диски и разделы, файловые
системы ext4/btrfs/xfs/FAT, RAID, LVM, LUKS, память и технологии
носителей, копирование и бэкап в Windows и Linux, удалённое
хранение NAS/облака/rsync, SSH для Debian, безопасность и
загрузчики GRUB/systemd-boot/UEFI с восстановлением. Практика —
Debian, команды копипастом, честные пределы: RAID и снимок не
бэкап, SMART не гарантирует, непроверенный бэкап — не бэкап.

## Карта модуля

| Файл | Что внутри |
|---|---|
| [01-karta-diski-razdely.md](01-karta-diski-razdely.md) | HDD/SSD/NVMe/eMMC/SD цифрами, SMART, сектора и выравнивание, MBR против GPT, разделы и UUID, lsblk/fdisk/parted, образы dd честно |
| [02-faylovye-sistemy.md](02-faylovye-sistemy.md) | inode и журнал против CoW, ext4/btrfs/xfs/FAT32/exFAT/NTFS выбор таблицей, mkfs/mount/fstab по UUID, fsck, TRIM, снимки btrfs, SD для МК и Периметра |
| [03-raid-lvm-shifrovanie.md](03-raid-lvm-shifrovanie.md) | RAID 0/1/5/6/10 ёмкостью цифрами, mdadm копипастом и замена диска, btrfs/ZFS честно, LVM и снимки, LUKS слоты и заголовок, стек GPT→LUKS→LVM→ФС |
| [04-zagruzka-uefi-grub-systemd-boot.md](04-zagruzka-uefi-grub-systemd-boot.md) | цепочка питание→UEFI→ESP→загрузчик→ядро→initramfs→systemd, Secure Boot и shim, efibootmgr, GRUB и systemd-boot копипастом, UKI, двойная загрузка Windows |
| [05-vosstanovlenie-diagnostika.md](05-vosstanovlenie-diagnostika.md) | симптом→проверка→лечение, grub rescue и initramfs shell, восстановление GRUB через chroot, fsck безопасно, ddrescue, testdisk/photorec, smartctl, бэкап 3-2-1 |
| [06-pamyat-i-tehnologii.md](06-pamyat-i-tehnologii.md) | иерархия регистры→кэш→RAM→SSD→HDD задержками, SRAM/DRAM, DDR4/DDR5 и каналы, ECC, page cache и swap/zram, NAND SLC–QLC и TBW, CMR против SMR, eMMC/SD износ |
| [07-kopirovanie-perenos-bekap.md](07-kopirovanie-perenos-bekap.md) | копия/зеркало/бэкап/образ/снимок разница, rsync/tar/restic/borg, robocopy и wbadmin/DISM в Windows, перенос Win↔Linux, клон на новый SSD, автоматизация и ротация |
| [08-udalennoe-hranenie.md](08-udalennoe-hranenie.md) | NAS свой против готового, SMB/NFS/iSCSI, облака S3 и rclone с шифрованием, rsync/ssh, WireGuard/Tailscale против проброса портов, удалённый бэкап append-only, домашняя схема |
| [09-ssh-debian-udalenny-dostup.md](09-ssh-debian-udalenny-dostup.md) | SSH механизм и ключи ed25519, config и права 700/600, hardening sshd, fail2ban честно, scp/rsync, туннели -L/-R/-D, jump host, диагностика ssh -v, самозапирание |
| [10-bezopasnost-hraneniya.md](10-bezopasnost-hraneniya.md) | модель угроз, LUKS/BitLocker и age/gpg, ключи и менеджер паролей, права минимум привилегий, обновления и файрвол, копии вне сети 3-2-1-1-0, безопасное удаление честно |

Примеры в `examples/`: `check_storage.sh` — только читает диски,
RAID, LVM, LUKS и загрузку; `disk_calc.py` — ёмкость RAID и время
перезаписи с `--selftest`; `fstab-example.txt` — fstab по UUID с
nofail для внешнего диска.

## Три правила, которые держат всю тему

1. RAID, снимок и синхронизация — не бэкап. Они мгновенно повторяют
   удаление и шифровальщика. Бэкап — отдельная копия, лучше вне
   сети, проверенная восстановлением.
2. Имена `/dev/sdX` не постоянны. В fstab, crypttab и скриптах —
   UUID, при замене диска сверяй серийник, а не букву.
3. Сначала не писать, потом чинить. Умирающий диск сначала
   копируют ddrescue в образ, файловую систему сначала проверяют
   `fsck -n`, загрузчик восстанавливают из rescue, а не
   переустановкой поверх данных.

Подпись скромно: идея Геннадий Веренич, реализация Muse.
