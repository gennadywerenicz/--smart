# Софт для работы с МК под Debian 12

Проверенный список: что ставится из apt, что ставится вручную и что
кружку не нужно. Нейтральный учебный материал, без обещаний.

## 1. Минимальный набор на слабый компьютер кружка

Ставить первым, этого хватает для пунктов 0-3 программы:

```bash
sudo apt install git build-essential make cmake ninja-build \
  gcc-arm-none-eabi binutils-arm-none-eabi gdb-multiarch \
  openocd stlink-tools dfu-util picocom tio can-utils \
  python3 python3-venv pipx mc htop
```

Плюс один редактор: VS Code или VSCodium (см. раздел 4) и, если
доступен, STM32CubeIDE. Всё остальное — по мере надобности.

## 2. Что реально есть в apt Debian 12

| Пакет | Что делает | Примечание |
|---|---|---|
| `git` | версии кода | локально работает без сети |
| `build-essential`, `make`, `cmake`, `ninja-build` | сборка | |
| `gcc-arm-none-eabi` | компилятор STM32 | в Debian 12 версия 12.2, старая, но рабочая; тянет `libnewlib-arm-none-eabi` |
| `binutils-arm-none-eabi` | размер, дизассемблер, objcopy | |
| `gdb-multiarch` | отладчик | обычного `gdb` для ARM мало |
| `openocd` | прошивка/отладка ST-Link, J-Link | в Debian 12 версия 0.12, G474 поддерживает |
| `stlink-tools` | `st-flash`, `st-info` | быстрый путь без OpenOCD |
| `dfu-util` | прошивка по USB DFU | встроенный bootloader STM32 |
| `picocom`, `tio`, `minicom`, `screen`, `putty` | терминалы UART | для кружка `tio` или `picocom`, minicom сложнее |
| `can-utils` | `candump`, `cansend`, `canplayer` | нужен адаптер SocketCAN, сама плата Nucleo CAN в компьютер не отдаёт |
| `wireshark` | пакеты, в том числе SocketCAN | права захвата — группа `wireshark` |
| `pulseview`, `sigrok-cli` | логический анализатор | честный путь для дешёвых FX2-анализаторов |
| `kicad` | схемы и платы | в Debian 12 версия 6.0, старая, файлы новее могут не открыться |
| `freecad`, `openscad` | корпуса, 3D | FreeCAD тяжёлый для слабого компа |
| `prusa-slicer` | печать | `cura` в Debian 12 нет |
| `libreoffice`, `doxygen` | документы | |
| `python3`, `python3-venv`, `pipx` | скрипты и графики | см. раздел 6 |
| `mc`, `htop`, `vim`, `nano` | мелочи | |

Команды терминалов:

```bash
tio /dev/ttyACM0 -b 115200        # выход Ctrl+T, q
picocom -b 115200 /dev/ttyACM0     # выход Ctrl+A, Ctrl+X
```

## 3. Чего в apt нет: ставится вручную

- **STM32CubeIDE, CubeMX, CubeProgrammer, CubeMonitor, Motor Control
  Workbench / Motor Pilot** — только с сайта ST, скачивание после
  регистрации, лицензия ST, не свободный софт. Доступность из РБ не
  гарантирована: ведущий заранее держит офлайн-копии установщиков и
  проверяет, что они ставятся без сети. CubeMX как отдельная программа
  постепенно сворачивается в пользу CubeIDE, рассчитывать на вечную
  отдельную версию не стоит.
- **VS Code** — репозиторий Microsoft, не apt Debian. Альтернатива
  **VSCodium** — та же основа без телеметрии Microsoft, но тоже свой
  репозиторий, и часть расширений из маркета Microsoft туда не ставится
  по лицензии; Cortex-Debug в Open VSX есть.
- **CLion** — коммерческая IDE JetBrains. Есть бесплатное использование
  для некоммерческих целей, но это не «бесплатно для студентов» без
  условий, и доступность/оплата из РБ — отдельный вопрос. Кружку не
  нужна, VS Code/VSCodium и CubeIDE закрывают всё.
- **Saleae Logic** — фирменная программа под фирменные анализаторы.
  Дешёвые клоны на FX2 с ней работают на птичьих правах и могут
  отвалиться с обновлением. Честный и стабильный путь для клона —
  PulseView + sigrok, прошивка fx2lafw.
- **SavvyCAN, Cangaroo** — в apt нет, собираются из исходников, нужен Qt.
  Ставить только на комп ведущего, не каждому ученику. Для логов
  хватает can-utils и Python.
- **Modbus Poll** — платная программа под Windows, в список для Debian
  не входит. **QModMaster** — старый проект, в Debian 12 пакета нет,
  собирать самому. Практичнее: Python + pymodbus в venv или свой
  логгер. Пакет `qmodbus` в Debian есть, но это другая программа.
- **draw.io** — онлайн-сервис; офлайн есть desktop-версия с GitHub,
  в apt нет. Для блок-схем хватает бумаги и LibreOffice Draw.
- **Obsidian** — бесплатный для личного использования, но не открытый;
  в apt нет. Альтернативы из apt: текстовые файлы и git, `zim`,
  `joplin` (тоже не в apt). Тетрадка кружка — просто папка .md в git.
- **Gitea** — проект разделился, живой форк называется **Forgejo**.
  Свой сервер кружку обычно не нужен: локальный git у каждого и
  общая флешка/папка закрывают задачу без администрирования.
- **Audacity как осциллограф** — хак из исходника убрать: звуковая
  карта не меряет постоянку, легко сжечь вход. Для сигналов —
  анализатор и осциллограф.

## 4. Тулчейн: apt или официальный Arm

- `gcc-arm-none-eabi` из Debian 12 — версия 12.2. Для G474 и кружка
  хватает. Плюс: ставится одной командой и работает офлайн из
  локального зеркала.
- Официальный Arm GNU Toolchain новее (13/14), скачивается tarball с
  сайта Arm без регистрации. Нужен, если проект требует свежий
  компилятор. Держать одну версию на весь кружок и записывать её в
  README проекта, иначе «у меня собирается, у тебя нет».
- OpenOCD из apt 0.12 G474 знает. Если плата новая и OpenOCD её не
  видит — сначала `st-info` из stlink-tools, потом уже думать про
  свежий OpenOCD из исходников.

## 5. Права доступа: udev и группы

Без этого плата видна только от root, классическая потеря часа.

```bash
sudo usermod -aG dialout,plugdev $USER   # UART и USB-устройства
# выйти и зайти заново, проверить: id
```

- Пакеты `openocd` и `stlink-tools` сами кладут udev-правила для
  ST-Link. Если ставили OpenOCD вручную — правила копировать самому.
- Для логического анализатора FX2 правила ставит пакет sigrok
  (`libsigrok`); если анализатор не виден без root — проверить
  `/etc/udev/rules.d/` и группу `plugdev`.
- USB CDC платы — `/dev/ttyACM0`, доступ даёт группа `dialout`.
- Wireshark без root — группа `wireshark`, ставится при установке
  пакета, вопрос debconf не пропускать молча.

## 6. Python в Debian 12

Системный Python помечен externally-managed: `pip install` в систему
запрещён и правильно. Пути:

```bash
python3 -m venv .venv && . .venv/bin/activate   # окружение проекта
pipx install <утилита>                          # отдельная утилита
sudo apt install python3-matplotlib python3-serial  # что есть в apt
```

Графики логов: `python3-matplotlib` из apt, без pip вообще.

## 7. Офлайн: село без интернета

- Ведущий один раз, где есть сеть, делает локальное зеркало нужных
  пакетов: `apt-get install --download-only <список>` и копирует
  `/var/cache/apt/archives/*.deb`, либо поднимает `apt-mirror`/
  `approx` на одном компе кружка. На месте: `sudo apt install ./*.deb`
  или локальный репозиторий через `dpkg-scanpackages`.
- Отдельно на флешке: установщики CubeIDE/CubeProgrammer, VS Code или
  VSCodium (.deb), даташиты и RM0440, программа кружка и правила G474.
- Проверить офлайн-установку дома на чистой виртуалке до выезда, а не
  на месте перед детьми.
- Резервные копии: проекты учеников — git; образ настроенного компа
  кружка — Clonezilla или просто список пакетов
  `dpkg --get-selections > packages.txt` плюс папка установщиков.

## 8. Проверка версий одной командой

```bash
git --version; arm-none-eabi-gcc --version | head -1; \
openocd --version 2>&1 | head -1; st-info --version; \
python3 --version; tio --version; candump -h 2>&1 | head -1
```

## 9. Что не ставить детям

- Всё сразу из полного списка: слабый комп утонет, ученик запутается.
- CLion, FreeCAD, SavvyCAN из исходников, свой Gitea/Forgejo сервер —
  это инструменты ведущего, а не первого года.
- Программы, требующие регистрации и аккаунтов, как обязательные:
  аккаунт — не условие учёбы.

## 10. Полный набор ведущего

Минимальный набор плюс: `kicad`, `pulseview`, `sigrok-cli`,
`wireshark`, `python3-matplotlib`, `python3-serial`, `doxygen`,
`libreoffice`, CubeIDE/CubeProgrammer офлайн, SavvyCAN собранный,
KiCad новее из backports при необходимости (проверить совместимость
файлов с тем, что у учеников).

## Исправления исходника

1. «Всё бесплатное, кроме CLion» — неверно: софт ST и Saleae Logic
   проприетарный с регистрацией, VS Code — репозиторий Microsoft,
   Modbus Poll платный и под Windows.
2. Saleae Logic для клонов за 500 рублей — нечестный и хрупкий путь,
   правильно PulseView/sigrok.
3. Audacity вместо осциллографа — убрать.
4. Gitea — живой форк Forgejo, и сервер кружку обычно не нужен.
5. `pip install` в систему в Debian 12 запрещён, нужны venv/pipx/apt.
6. Не было udev-правил и групп dialout/plugdev — без них плата не
   видна обычному пользователю.
7. Версии в Debian 12 старые: gcc-arm 12.2, KiCad 6.0, OpenOCD 0.12 —
   это надо знать и держать одну версию на кружок.
8. Cura в Debian 12 нет, есть prusa-slicer. QModMaster и SavvyCAN
   в apt нет. draw.io и Obsidian в apt нет.
9. can-utils без адаптера SocketCAN CAN машины не послушает.
10. Не было минимального набора, офлайн-варианта и проверки версий.
