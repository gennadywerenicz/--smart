#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Оконное приложение ПК <-> МК на tkinter. Идея: Геннадий Веренич · Реализация: Muse

tkinter есть в стандартном Python (Debian: пакет python3-tk), ставить нечего.
Запуск: python3 gui_app.py --sim | --port /dev/ttyUSB0 | --tcp 192.168.1.50

Главное правило окна: главный поток только рисует. Приём - фоновый поток
Client, события в окно - через очередь queue и опрос root.after(50).
Трогать виджеты из чужого потока нельзя: зависания и падения без причины.
"""
import argparse
import queue      # очередь событий поток чтения -> окно
import struct
import threading  # команды с ожиданием ACK - не в главном потоке
import tkinter as tk
from tkinter import ttk  # современные виджеты: кнопки, поля, рамки

from pc_link import Client, MemoryTransport, Simulator, TcpTransport, UdpTransport
from pc_link import SerialTransport


class App:
    """Окно оператора: подключение, кнопки каналов, телеметрия, журнал."""

    def __init__(self, root, transport, sim=None):
        self.root = root
        self.sim = sim
        self.events = queue.Queue()    # сюда кладёт поток чтения
        self.cli = Client(
            transport,
            on_telemetry=lambda f: self.events.put(("telem", f)),
            on_log=lambda s: self.events.put(("log", s)))
        root.title("ПК <-> МК")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        frm = ttk.Frame(root, padding=10)
        frm.grid(sticky="nsew")
        self.status = ttk.Label(frm, text="связь: есть (телеметрия покажет правду)")
        self.status.grid(row=0, column=0, columnspan=4, sticky="w")
        self.temp = ttk.Label(frm, text="температура: -", font=("", 14))
        self.temp.grid(row=1, column=0, columnspan=4, sticky="w", pady=6)

        # Кнопки каналов: SET целевого состояния, не TOGGLE (повтор безопасен)
        for ch in (1, 2):
            ttk.Label(frm, text=f"Канал {ch}").grid(row=1 + ch, column=0)
            ttk.Button(frm, text="Вкл",
                       command=lambda c=ch: self.send_set(c, 1)).grid(row=1 + ch, column=1)
            ttk.Button(frm, text="Выкл",
                       command=lambda c=ch: self.send_set(c, 0)).grid(row=1 + ch, column=2)

        ttk.Label(frm, text="Уставка").grid(row=4, column=0)
        self.entry = ttk.Entry(frm, width=10)
        self.entry.insert(0, "2350")   # сотые градуса целым, не float текстом
        self.entry.grid(row=4, column=1)
        ttk.Button(frm, text="Задать",
                   command=self.send_setpoint).grid(row=4, column=2)

        self.log = tk.Text(frm, width=64, height=12, state="disabled")
        self.log.grid(row=5, column=0, columnspan=4, pady=8)
        self.root.after(50, self.poll_events)   # опрос очереди 20 раз в секунду

    def log_line(self, s):
        """Журнал: только из главного потока."""
        self.log.configure(state="normal")
        self.log.insert("end", s + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def send_set(self, channel, value):
        """Команда в отдельном потоке: ожидание ACK не морозит окно."""
        def work():
            try:
                ack = self.cli.set_channel(channel, value)
                self.events.put(("log", f"канал {channel}={value}: "
                                        f"{'ACK' if ack.type == 0x80 else 'NACK'}"))
            except Exception as e:
                self.events.put(("log", f"ошибка связи: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def send_setpoint(self):
        try:
            value = int(self.entry.get())   # ввод оператора проверяем здесь
        except ValueError:
            self.log_line("уставка должна быть целым числом")
            return
        self.send_set(10, value)            # канал 10 - уставка по договору

    def poll_events(self):
        """Главный поток забирает события очереди и рисует."""
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "telem" and len(data.payload) == 7:
                    temp, relay, up = struct.unpack("<hBI", data.payload)
                    self.temp.configure(text=f"температура: {temp/100:.2f} C, "
                                             f"канал1={relay}, uptime={up} c")
                    self.status.configure(text="связь: телеметрия идёт")
                elif kind == "log":
                    self.log_line(data)
        except queue.Empty:
            pass
        self.root.after(50, self.poll_events)   # следующий опрос

    def on_close(self):
        self.cli.close()
        if self.sim:
            self.sim.close()
        self.root.destroy()


def main():
    ap = argparse.ArgumentParser(description="ПК <-> МК, окно")
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--rs485", action="store_true")
    ap.add_argument("--tcp")
    ap.add_argument("--udp")
    ap.add_argument("--netport", type=int, default=5000)
    args = ap.parse_args()

    sim = None
    if args.sim:
        a, b = MemoryTransport.pair()
        sim, transport = Simulator(b), a
    elif args.port:
        transport = SerialTransport(args.port, args.baud, rs485=args.rs485)
    elif args.tcp:
        transport = TcpTransport(args.tcp, args.netport)
    elif args.udp:
        transport = UdpTransport(args.udp, args.netport)
    else:
        ap.error("нужен один из --sim/--port/--tcp/--udp")

    root = tk.Tk()
    App(root, transport, sim)
    root.mainloop()    # главный цикл окна; всё остальное - потоки и очередь


if __name__ == "__main__":
    main()
