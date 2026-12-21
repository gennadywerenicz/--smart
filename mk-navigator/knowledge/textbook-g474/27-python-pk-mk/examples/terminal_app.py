#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Терминальное приложение ПК <-> МК. Идея: Геннадий Веренич · Реализация: Muse

Запуск:
  python3 terminal_app.py --sim                 # без железа, симулятор
  python3 terminal_app.py --port /dev/ttyUSB0   # RS485/USART через pyserial
  python3 terminal_app.py --tcp 192.168.1.50    # Ethernet TCP, порт 5000
  python3 terminal_app.py --udp 192.168.1.50    # Ethernet UDP
Команды: set <канал> <значение> | get | help | quit
"""
import argparse   # разбор аргументов командной строки
import struct     # разбор payload телеметрии
import sys

from pc_link import Client, MemoryTransport, Simulator, TcpTransport, UdpTransport
from pc_link import SerialTransport, T_GET


def on_telemetry(f):
    """Телеметрия печатается из потока чтения; в терминале это допустимо,
    в окне так нельзя - там очередь и after(), см. gui_app.py."""
    if len(f.payload) == 7:
        temp, relay, up = struct.unpack("<hBI", f.payload)
        print(f"\r[телеметрия seq={f.seq}] {temp/100:.2f} C, канал1={relay}, "
              f"uptime={up} c\n> ", end="", flush=True)


def main():
    ap = argparse.ArgumentParser(description="ПК <-> МК, терминал")
    ap.add_argument("--sim", action="store_true", help="симулятор вместо железа")
    ap.add_argument("--port", help="serial порт: /dev/ttyUSB0 или COM3")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--rs485", action="store_true", help="аппаратный RS485 режим адаптера")
    ap.add_argument("--tcp", help="IP адрес МК, TCP")
    ap.add_argument("--udp", help="IP адрес МК, UDP")
    ap.add_argument("--netport", type=int, default=5000)
    args = ap.parse_args()

    sim = None
    if args.sim:
        a, b = MemoryTransport.pair()
        sim = Simulator(b)             # фейковый МК на втором конце
        transport = a
    elif args.port:
        transport = SerialTransport(args.port, args.baud, rs485=args.rs485)
    elif args.tcp:
        transport = TcpTransport(args.tcp, args.netport)
    elif args.udp:
        transport = UdpTransport(args.udp, args.netport)
    else:
        ap.error("нужен один из --sim/--port/--tcp/--udp")

    cli = Client(transport, on_telemetry=on_telemetry, on_log=print)
    print("Команды: set <канал> <значение> | get | quit")
    try:
        while True:
            line = input("> ").strip().split()
            if not line:
                continue
            if line[0] == "quit":
                break
            try:
                if line[0] == "set" and len(line) == 3:
                    ack = cli.set_channel(int(line[1]), int(line[2]))
                    print("ACK" if ack.type == 0x80 else "NACK", ack.payload.hex())
                elif line[0] == "get":
                    ack = cli.send_command(T_GET)
                    print("ACK", ack.payload.hex())
                else:
                    print("не понял: set 1 1 / get / quit")
            except (TimeoutError, ConnectionError) as e:
                print("ошибка связи:", e)   # честно оператору, не молча
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        cli.close()
        if sim:
            sim.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
