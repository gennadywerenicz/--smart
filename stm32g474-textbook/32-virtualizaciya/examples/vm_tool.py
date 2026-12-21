#!/usr/bin/env python3
"""Список и управление VM через virsh из Python, без libvirt-библиотеки.

Копипаст-конструктор: когда скриптов станет много, переходи на
libvirt API (python3-libvirt), а не парси вывод virsh дальше.

Использование:
    ./vm_tool.py list
    ./vm_tool.py start ИМЯ
    ./vm_tool.py shutdown ИМЯ     # корректно, через ACPI
    ./vm_tool.py snapshot ИМЯ clean
    ./vm_tool.py --selftest       # без гипервизора, на моках
"""
import subprocess
import sys

VIRSH = ["virsh", "-c", "qemu:///system"]


def run_virsh(args, runner=subprocess.run):
    """Выполнить virsh; вернуть stdout или бросить RuntimeError с stderr."""
    proc = runner(VIRSH + args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "virsh failed")
    return proc.stdout


def parse_list(output):
    """Разобрать вывод `virsh list --all` в список (id, name, state)."""
    vms = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 3 or parts[0] == "Id" or set(line.strip()) <= {"-"}:
            continue
        vms.append((parts[0], parts[1], " ".join(parts[2:])))
    return vms


def list_vms(runner=subprocess.run):
    return parse_list(run_virsh(["list", "--all"], runner))


def start(name, runner=subprocess.run):
    return run_virsh(["start", name], runner)


def shutdown(name, runner=subprocess.run):
    # shutdown, не destroy: destroy рубит питание как выдернутый шнур.
    return run_virsh(["shutdown", name], runner)


def snapshot(name, snap, runner=subprocess.run):
    return run_virsh(["snapshot-create-as", name, snap], runner)


def selftest():
    sample = (
        " Id   Name          State\n"
        "------------------------------\n"
        " 1    debian-test   running\n"
        " -    win-diag      shut off\n"
    )
    vms = parse_list(sample)
    assert vms == [("1", "debian-test", "running"),
                   ("-", "win-diag", "shut off")], vms

    calls = []

    class FakeProc:
        returncode = 0
        stdout = sample
        stderr = ""

    def fake_runner(cmd, capture_output, text):
        calls.append(cmd)
        return FakeProc()

    assert list_vms(fake_runner) == vms
    start("debian-test", fake_runner)
    shutdown("debian-test", fake_runner)
    snapshot("debian-test", "clean", fake_runner)
    assert calls[1][-2:] == ["start", "debian-test"], calls
    assert calls[2][-2:] == ["shutdown", "debian-test"], calls
    assert "destroy" not in sum(calls, []), "destroy запрещён в этом инструменте"

    class FailProc:
        returncode = 1
        stdout = ""
        stderr = "error: failed to get domain"

    try:
        run_virsh(["start", "nope"],
                  lambda *a, **k: FailProc())
        raise AssertionError("ошибка virsh должна бросать RuntimeError")
    except RuntimeError as exc:
        assert "failed to get domain" in str(exc)

    print("selftest OK: parse, start/shutdown/snapshot, ошибка virsh")
    return 0


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if argv == ["list"]:
        for vm_id, name, state in list_vms():
            print(f"{vm_id:>4}  {name:<20} {state}")
        return 0
    if len(argv) == 2 and argv[0] in ("start", "shutdown"):
        print(globals()[argv[0]](argv[1]).strip())
        return 0
    if len(argv) == 3 and argv[0] == "snapshot":
        print(snapshot(argv[1], argv[2]).strip())
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
