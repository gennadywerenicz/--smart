"""Синтетические тепловые кадры для тестов и демонстрации.

Фон: холодное небо сверху, дорога теплее снизу, детерминированный
шум без генератора случайных чисел (тесты воспроизводимы).
Зверь — тёплый эллипс, знак — тёплый неподвижный прямоугольник.
Это проверка логики, не доказательство работы на настоящем звере.
"""
import math

from .config import Config


def empty_frame(cfg: Config, sky_c: float = -8.0, road_c: float = -1.0):
    frame = []
    for y in range(cfg.height_px):
        frac = y / max(1, cfg.height_px - 1)
        base = sky_c + (road_c - sky_c) * frac
        row = []
        for x in range(cfg.width_px):
            noise = 0.4 * math.sin(x * 12.9898 + y * 78.233)
            row.append(base + noise)
        frame.append(row)
    return frame


def draw_ellipse(frame, cx, cy, w_px, h_px, temp_c):
    """Тёплое пятно зверя: эллипс w x h пикселей с центром cx, cy."""
    H = len(frame)
    W = len(frame[0])
    rx = max(0.5, w_px / 2.0)
    ry = max(0.5, h_px / 2.0)
    for y in range(max(0, int(cy - ry)), min(H, int(cy + ry) + 1)):
        for x in range(max(0, int(cx - rx)), min(W, int(cx + rx) + 1)):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                frame[y][x] = temp_c
    return frame


def draw_rect(frame, cx, cy, w_px, h_px, temp_c):
    """Тёплый неподвижный объект: знак, столб, нагретый камень."""
    H = len(frame)
    W = len(frame[0])
    for y in range(max(0, int(cy - h_px / 2)), min(H, int(cy + h_px / 2) + 1)):
        for x in range(max(0, int(cx - w_px / 2)), min(W, int(cx + w_px / 2) + 1)):
            frame[y][x] = temp_c
    return frame
