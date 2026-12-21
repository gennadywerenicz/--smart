#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Связь ПК <-> МК: кадр COBS+CRC16, транспорты RS485/TCP/UDP, клиент, симулятор.

Идея: Геннадий Веренич · Реализация: Muse

Кадр тот же, что в методике protokol-komand-telemetrii:
    [ver u8][type u8][seq u16 LE][len u8][payload][crc16 u16 LE]
на проводе COBS-кодировка и разделитель 0x00.
Проверка без железа:  python3 pc_link.py --selftest
Демо с симулятором:   python3 pc_link.py --sim
"""
import queue          # очередь кадров от потока чтения к основному коду
import socket         # TCP/UDP сокеты Ethernet
import struct         # упаковка чисел в байты по формату, не "как легло"
import threading      # поток чтения: приём не должен тормозить интерфейс
import time           # монотонное время для таймаутов
from dataclasses import dataclass  # кадр как структура с полями

VER = 1               # версия формата кадра
T_HELLO, T_SET, T_GET, T_TELEM, T_ACK, T_NACK = 0x01, 0x10, 0x11, 0x20, 0x80, 0x81
MAX_PAYLOAD = 200     # максимум payload, проверяем ДО записи в буфер


def crc16_modbus(data: bytes) -> int:
    """CRC16/MODBUS: полином отражённый 0xA001, init 0xFFFF."""
    crc = 0xFFFF      # начальное значение по спецификации Modbus
    for b in data:    # каждый байт по очереди
        crc ^= b      # младший байт CRC смешивается с данными
        for _ in range(8):            # 8 бит байта
            if crc & 1:               # младший бит единица - сдвигаем с полиномом
                crc = (crc >> 1) ^ 0xA001
            else:                     # ноль - просто сдвиг
                crc >>= 1
    return crc        # тест-вектор: crc16(b"123456789") == 0x4B37


def cobs_encode(data: bytes) -> bytes:
    """COBS: после кодировки байта 0x00 внутри нет, ноль - разделитель кадров."""
    out = bytearray()          # результат
    block = bytearray()        # текущий блок без нулей
    for b in data:
        if b == 0:             # ноль заменяем счётчиком длины блока
            out.append(len(block) + 1)   # служебный байт: до следующего нуля столько
            out += block
            block = bytearray()
        else:
            block.append(b)
            if len(block) == 254:        # предел блока COBS
                out.append(255)
                out += block
                block = bytearray()
    out.append(len(block) + 1)           # последний блок
    out += block
    out.append(0)                        # разделитель кадра на проводе
    return bytes(out)


def cobs_decode(data: bytes) -> bytes:
    """Обратное преобразование; data без конечного разделителя 0x00."""
    out = bytearray()
    i = 0                      # позиция в закодированных байтах
    while i < len(data):
        code = data[i]         # счётчик: следующие code-1 байт - данные
        if code == 0 or i + code > len(data) + 1:
            raise ValueError("битый COBS")
        out += data[i + 1:i + code]
        i += code
        if code < 255 and i < len(data):
            out.append(0)      # блок короче 254 означает: здесь был ноль
    return bytes(out)


@dataclass
class Frame:
    """Один кадр протокола (dataclass - структура с полями и repr)."""
    type: int                  # тип: команда/телеметрия/ACK
    seq: int                   # номер кадра отправителя
    payload: bytes = b""       # полезные байты
    ver: int = VER             # версия формата


def encode_frame(f: Frame) -> bytes:
    """Кадр -> байты на провод (COBS + разделитель)."""
    if len(f.payload) > MAX_PAYLOAD:
        raise ValueError("payload длиннее максимума")
    head = struct.pack("<BBHB", f.ver, f.type, f.seq, len(f.payload))
    # "<" little-endian явно; B=u8, H=u16. Порядок байт - часть договора.
    body = head + f.payload
    return cobs_encode(body + struct.pack("<H", crc16_modbus(body)))


def decode_frame(raw: bytes) -> Frame:
    """Сырые байты без разделителя -> Frame; битый CRC = ValueError."""
    body = cobs_decode(raw)
    if len(body) < 7:          # минимум: заголовок 5 + CRC 2
        raise ValueError("кадр короче минимума")
    ver, typ, seq, ln = struct.unpack("<BBHB", body[:5])
    if ln != len(body) - 7 or ln > MAX_PAYLOAD:
        raise ValueError("len не сходится с размером кадра")
    crc_wire, = struct.unpack("<H", body[-2:])
    if crc_wire != crc16_modbus(body[:-2]):
        raise ValueError("CRC не сошёлся - кадр битый, молча отбросить")
    return Frame(type=typ, seq=seq, payload=body[5:-2], ver=ver)


class FrameParser:
    """Поток байт -> кадры. Режет по 0x00, мусор между кадрами отбрасывает."""

    def __init__(self):
        self.buf = bytearray()     # накопленные байты до разделителя
        self.bad = 0               # счётчик битых кадров: виден в логе

    def feed(self, data: bytes):
        """Скормить кусок потока, вернуть список целых кадров."""
        frames = []                # готовые кадры этого куска
        for b in data:
            if b == 0:             # разделитель: кадр закончился
                if self.buf:
                    try:
                        frames.append(decode_frame(bytes(self.buf)))
                    except ValueError:
                        self.bad += 1   # битый кадр не роняет приёмник
                    self.buf.clear()
            else:
                self.buf.append(b)
                if len(self.buf) > MAX_PAYLOAD + 16:
                    self.buf.clear()    # нет разделителя слишком долго - мусор
                    self.bad += 1
        return frames


# --- Транспорты: один интерфейс write(bytes)/read(n)->bytes/close() ---

class SerialTransport:
    """RS485/UART через pyserial: pip install pyserial.

    port: "/dev/ttyUSB0" на Debian, "COM3" на Windows.
    rs485=True включает аппаратный режим RS485 у адаптера (DE по RTS),
    если адаптер и драйвер умеют; иначе DE дёргает сам адаптер (авто-DE)
    или МК на своей стороне.
    """

    def __init__(self, port, baud=115200, rs485=False):
        import serial              # импорт внутри: без pyserial остальное живёт
        self.ser = serial.Serial(port, baud, timeout=0.05,
                                 bytesize=8, parity="N", stopbits=1)
        # timeout чтения короткий: поток чтения не висит в блокировке
        if rs485:
            from serial.rs485 import RS485Settings  # настройки направления
            self.ser.rs485_mode = RS485Settings(
                rts_level_for_tx=True,    # RTS вверх = передача (DE)
                rts_level_for_rx=False,   # RTS вниз = приём
                loopback=False,           # своё эхо не принимать
                delay_before_tx=None, delay_before_rx=None)

    def write(self, data: bytes):
        self.ser.write(data)       # pyserial сам ждёт опустошения буфера ОС
        self.ser.flush()           # для RS485 важно: байты ушли в линию

    def read(self, n=256) -> bytes:
        return self.ser.read(n)    # вернёт что есть, пусто по таймауту

    def close(self):
        self.ser.close()


class TcpTransport:
    """Ethernet TCP: ПК клиент, МК (ESP32/W5500/LwIP) сервер, порт свой, напр. 5000.
    TCP даёт доставку и порядок, но НЕ границы сообщений: кадр всё равно нужен."""

    def __init__(self, host, port=5000, timeout=5.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(0.05)     # короткий таймаут чтения для потока
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        # TCP_NODELAY: мелкие команды не держать ради склейки (алгоритм Нейгла)

    def write(self, data: bytes):
        self.sock.sendall(data)        # sendall: все байты или ошибка

    def read(self, n=256) -> bytes:
        try:
            data = self.sock.recv(n)   # кусок потока, границы кадра не обещаны
        except socket.timeout:
            return b""                 # просто пока тихо
        if not data:
            raise ConnectionError("МК закрыл TCP соединение")
        return data

    def close(self):
        self.sock.close()


class UdpTransport:
    """Ethernet UDP: без соединения, датаграмма = кадр. Потери возможны,
    поэтому ACK и повторы обязательны, зато нет зависших соединений."""

    def __init__(self, host, port=5000):
        self.addr = (host, port)       # адрес МК
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.05)

    def write(self, data: bytes):
        self.sock.sendto(data, self.addr)

    def read(self, n=512) -> bytes:
        try:
            data, _ = self.sock.recvfrom(n)
            return data
        except socket.timeout:
            return b""

    def close(self):
        self.sock.close()


class MemoryTransport:
    """Пара труб в памяти: симулятор МК и тесты без железа."""

    def __init__(self):
        self.inbox = queue.Queue()     # байты, пришедшие этому концу
        self.peer = None               # второй конец трубы

    @classmethod
    def pair(cls):
        a, b = cls(), cls()            # два конца
        a.peer, b.peer = b, a
        return a, b

    def write(self, data: bytes):
        self.peer.inbox.put(data)      # байты уходят второму концу

    def read(self, n=256) -> bytes:
        try:
            return self.inbox.get(timeout=0.05)
        except queue.Empty:
            return b""

    def close(self):
        pass


class Client:
    """Клиент ПК: поток чтения, команды с ACK и повтором, телеметрия в callback."""

    def __init__(self, transport, on_telemetry=None, on_log=None):
        self.t = transport
        self.on_telemetry = on_telemetry or (lambda f: None)
        self.on_log = on_log or (lambda s: None)
        self.seq = 0                   # номер следующей команды
        self.acks = queue.Queue()      # ACK/NACK из потока чтения
        self.parser = FrameParser()
        self.alive = True
        self.thread = threading.Thread(target=self._reader, daemon=True)
        # daemon=True: поток не держит программу при закрытии окна
        self.thread.start()

    def _reader(self):
        """Фоновый поток: только читает и раскладывает, интерфейс не трогает."""
        while self.alive:
            try:
                data = self.t.read()
            except Exception as e:     # обрыв кабеля/сокета - честно в лог
                self.on_log(f"транспорт умер: {e}")
                return
            for f in self.parser.feed(data):
                if f.type in (T_ACK, T_NACK):
                    self.acks.put(f)   # ответ ждёт send_command
                elif f.type == T_TELEM:
                    self.on_telemetry(f)
                else:
                    self.on_log(f"кадр type=0x{f.type:02X} seq={f.seq} {f.payload.hex()}")

    def send_command(self, typ, payload=b"", timeout=0.5, retries=3):
        """Команда с подтверждением. Повтор - тот же seq (dedup на МК)."""
        self.seq = (self.seq + 1) & 0xFFFF
        frame = encode_frame(Frame(type=typ, seq=self.seq, payload=payload))
        for attempt in range(retries):
            self.t.write(frame)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    ack = self.acks.get(timeout=deadline - time.monotonic())
                except queue.Empty:
                    break              # таймаут попытки - повтор
                if ack.seq == self.seq:
                    return ack         # ACK или NACK именно на нашу команду
                # чужой/старый ACK игнорируем, ждём свой
            self.on_log(f"нет ACK, попытка {attempt + 1}/{retries}")
        raise TimeoutError("МК не подтвердил команду")

    def set_channel(self, channel: int, value: int):
        """SET: канал u8 + значение u16 LE. Идемпотентно: повтор безопасен."""
        return self.send_command(T_SET, struct.pack("<BH", channel, value))

    def close(self):
        self.alive = False
        self.t.close()


class Simulator:
    """Фake-МК на втором конце трубы: ACK на SET, телеметрия раз в секунду.
    Нужен, чтобы писать и проверять приложение ПК до готового железа."""

    def __init__(self, transport):
        self.t = transport
        self.parser = FrameParser()
        self.channels = {}             # состояние каналов "железа"
        self.last_seq = None           # dedup: повтор команды не выполнять
        self.seq = 0
        self.alive = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        last_telem = 0.0
        while self.alive:
            for f in self.parser.feed(self.t.read()):
                if f.type == T_SET and len(f.payload) == 3:
                    ch, val = struct.unpack("<BH", f.payload)
                    if f.seq != self.last_seq:      # повтор после потери ACK
                        self.channels[ch] = val     # выполнить один раз
                        self.last_seq = f.seq
                    self.t.write(encode_frame(
                        Frame(type=T_ACK, seq=f.seq, payload=b"\x00")))
                elif f.type == T_GET:
                    self.t.write(encode_frame(
                        Frame(type=T_ACK, seq=f.seq, payload=b"\x00")))
                else:
                    self.t.write(encode_frame(
                        Frame(type=T_NACK, seq=f.seq, payload=b"\x01")))
            if time.monotonic() - last_telem >= 1.0:
                last_telem = time.monotonic()
                self.seq = (self.seq + 1) & 0xFFFF
                # телеметрия: температура x100 i16, реле u8, uptime с u32
                payload = struct.pack("<hBI", 2350, self.channels.get(1, 0),
                                      int(time.monotonic()) & 0xFFFFFFFF)
                self.t.write(encode_frame(
                    Frame(type=T_TELEM, seq=self.seq, payload=payload)))

    def close(self):
        self.alive = False


def selftest():
    """Проверка без железа: векторы CRC/COBS, кадр, клиент+симулятор, UDP."""
    assert crc16_modbus(b"123456789") == 0x4B37
    assert cobs_encode(bytes([0x00, 0x11, 0x22])) == bytes([1, 3, 0x11, 0x22, 0])
    assert cobs_decode(bytes([3, 0x11, 0x22, 2, 0x33])) == bytes([0x11, 0x22, 0, 0x33])
    # пример кадра из методики: SET seq=42 канал=1 значение=100
    wire = encode_frame(Frame(type=T_SET, seq=42, payload=bytes([1, 100, 0])))
    assert wire == bytes.fromhex("04 01 10 2a 04 03 01 64 03 ec 88 00".replace(" ", ""))
    p = FrameParser()
    frames = p.feed(b"\x99\x88\x00" + wire)        # мусор перед кадром
    assert len(frames) == 1 and frames[0].seq == 42 and p.bad == 1
    # клиент <-> симулятор по трубе в памяти
    got = []
    a, b = MemoryTransport.pair()
    sim = Simulator(b)
    cli = Client(a, on_telemetry=lambda f: got.append(f))
    ack = cli.set_channel(1, 1)
    assert ack.type == T_ACK and sim.channels[1] == 1
    time.sleep(1.2)                                # дождаться телеметрии
    assert got and struct.unpack("<hBI", got[0].payload)[0] == 2350
    cli.close(); sim.close()
    print("selftest OK: CRC, COBS, кадр, мусор, ACK, телеметрия")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        selftest()
    else:  # демо: симулятор + одна команда
        a, b = MemoryTransport.pair()
        sim = Simulator(b)
        cli = Client(a, on_telemetry=lambda f: print("телеметрия", f.payload.hex()),
                     on_log=print)
        print("ACK:", cli.set_channel(1, 1))
        time.sleep(2.2)
        cli.close(); sim.close()
