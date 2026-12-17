"""Протокол верхний уровень -> G474: 'T <seq> <x_mdeg> <y_mdeg> <led>*<CRC8 hex>\\n'.
Транспорт подставляется: serial на верхнем уровне, фейк в тестах."""


def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode_command(seq, angle_x_deg, angle_y_deg, aux_on) -> bytes:
    body = f"T {seq} {round(angle_x_deg * 1000)} {round(angle_y_deg * 1000)} {1 if aux_on else 0}"
    return f"{body}*{crc8(body.encode()):02X}\n".encode()


class G474Link:
    def __init__(self, transport=None):
        self.transport = transport      # объект с write(bytes) или None
        self.seq = 0
        self.sent = []                  # для тестов/эмуляции

    def send(self, command):
        self.seq += 1
        msg = encode_command(self.seq, command.angle_x_deg,
                             command.angle_y_deg, command.aux_on)
        self.sent.append(msg)
        if self.transport is not None:
            self.transport.write(msg)
        return msg
