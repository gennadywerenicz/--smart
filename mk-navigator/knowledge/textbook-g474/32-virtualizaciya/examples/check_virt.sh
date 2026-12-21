#!/bin/sh
# Проверка готовности машины к KVM. Только читает, ничего не меняет.
set -u
fail=0

if grep -Eq '(vmx|svm)' /proc/cpuinfo; then
    echo "OK   процессор умеет VT-x/AMD-V"
else
    echo "FAIL в /proc/cpuinfo нет vmx/svm: виртуализация выключена в BIOS или процессор не умеет"
    fail=1
fi

if [ -e /dev/kvm ]; then
    echo "OK   /dev/kvm есть"
    if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
        echo "OK   /dev/kvm доступен текущему пользователю"
    else
        echo "FAIL нет доступа к /dev/kvm: добавь себя в группу kvm и перелогинься"
        fail=1
    fi
else
    echo "FAIL /dev/kvm нет: модуль kvm не загружен или VT-x выключен"
    fail=1
fi

if id -nG | grep -qw libvirt; then
    echo "OK   пользователь в группе libvirt"
else
    echo "WARN пользователь не в группе libvirt: virsh qemu:///system будет просить root"
fi

if command -v virsh >/dev/null 2>&1; then
    echo "OK   virsh установлен: $(virsh --version 2>/dev/null)"
else
    echo "WARN virsh нет: sudo apt install libvirt-clients libvirt-daemon-system"
fi

if command -v qemu-system-x86_64 >/dev/null 2>&1; then
    echo "OK   qemu-system-x86_64 установлен"
else
    echo "WARN qemu нет: sudo apt install qemu-system-x86"
fi

exit "$fail"
