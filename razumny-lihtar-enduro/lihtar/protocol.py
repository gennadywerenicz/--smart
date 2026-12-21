"""Протокол Pi -> G474 по UART: одна строка, seq + CRC8.

Формат: $LH,<seq>,<x*100>,<y*100>,<beam 0/1>*<CRC8 hex>\\n
G474 обязан: проверять CRC и диапазон, при молчании >300 мс гасить
луч и вести серво в центр сам, без Pi. Прошивка-ядро: firmware/.
"""


def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode(seq, x_deg, y_deg, beam_on):
    body = f"LH,{int(seq) & 0xFFFF},{int(round(x_deg * 100))}," \
           f"{int(round(y_deg * 100))},{1 if beam_on else 0}"
    return f"${body}*{crc8(body.encode()):02X}\n".encode()


def decode(frame: bytes):
    """Разобрать кадр; None при любой порче. Возвращает dict."""
    try:
        text = frame.decode().strip()
        if not text.startswith("$") or "*" not in text:
            return None
        body, crc_hex = text[1:].rsplit("*", 1)
        if crc8(body.encode()) != int(crc_hex, 16):
            return None
        parts = body.split(",")
        if len(parts) != 5 or parts[0] != "LH":
            return None
        return {
            "seq": int(parts[1]),
            "servo_x_deg": int(parts[2]) / 100.0,
            "servo_y_deg": int(parts[3]) / 100.0,
            "beam_on": parts[4] == "1",
        }
    except (ValueError, UnicodeDecodeError):
        return None
