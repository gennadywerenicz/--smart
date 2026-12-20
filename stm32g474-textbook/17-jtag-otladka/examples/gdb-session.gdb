# Сессия GDB: STM32G474 через OpenOCD
# Идея: Геннадий Веренич · Реализация: Muse
# Запуск: сначала openocd -f openocd-g474.cfg, затем
#         arm-none-eabi-gdb -x gdb-session.gdb firmware.elf
# Аппаратного теста не было, команды по документации GDB/OpenOCD.

target extended-remote :3333
monitor reset halt
load
break main
continue

# Дальше руками по ситуации:
#   next / step            шаг через вызов / внутрь вызова
#   info registers         регистры ядра
#   bt                     стек вызовов
#   x/16xw 0x20000000      16 слов памяти с начала RAM
#   watch flag_state       останов при записи в переменную (DWT)
#   print variable         значение переменной
#   monitor mdw 0x08000000 4   прочитать 4 слова flash через OpenOCD
#   monitor reset run      сброс и запуск без останова
