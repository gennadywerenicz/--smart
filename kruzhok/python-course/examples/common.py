"""Общие помощники примеров кружка."""
import argparse, os, sys
import serial
from serial.tools import list_ports

def add_port_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--port", default=os.environ.get("KRUZHOK_PORT"),
                   help="Порт, например /dev/ttyACM0 (Nucleo) или /dev/ttyUSB0; "
                        "можно задать KRUZHOK_PORT")
    p.add_argument("--baud", type=int, default=115200)

def open_serial(args) -> serial.Serial:
    port = args.port
    if not port:
        ports = [x.device for x in list_ports.comports()]
        print("Порт не задан. Найдено:", ", ".join(ports) or "ничего", file=sys.stderr)
        print("Запуск: python3 script.py --port /dev/ttyACM0", file=sys.stderr)
        raise SystemExit(2)
    try:
        return serial.Serial(port, args.baud, timeout=1)
    except serial.SerialException as e:
        print(f"Не открылся {port}: {e}", file=sys.stderr)
        print("Проверь: плата подключена, порт верный, пользователь в группе dialout "
              "(id; sudo usermod -aG dialout $USER, потом перелогиниться).", file=sys.stderr)
        raise SystemExit(1)

def read_line(ser: serial.Serial) -> str | None:
    """Одна строка целиком; None при таймауте или мусоре. Частичные строки не отдаём."""
    raw = ser.readline()
    if not raw or not raw.endswith(b"\n"):
        return None
    return raw.decode("utf-8", errors="replace").strip()
