"""Геометрия: пиксели на звере, сектор, время, тормозной путь.

Всё считается из поля зрения и размера матрицы, без веры в паспорт:
f_px = (W/2) / tan(FOV/2). Дальше размер пятна в пикселях —
размер зверя, делённый на размер одного пикселя на этой дистанции.
"""
import math

from .config import Config


def focal_px(cfg: Config) -> float:
    """Фокусное расстояние в пикселях по горизонтали."""
    return (cfg.width_px / 2.0) / math.tan(math.radians(cfg.fov_x_deg / 2.0))


def pixel_size_m(cfg: Config, dist_m: float) -> float:
    """Сколько метров закрывает один пиксель на дистанции dist_m."""
    return dist_m / focal_px(cfg)


def animal_px(cfg: Config, dist_m: float, w_m: float, h_m: float):
    """Размер зверя w x h метров в пикселях на дистанции dist_m."""
    px = pixel_size_m(cfg, dist_m)
    return w_m / px, h_m / px


def frame_width_m(cfg: Config, dist_m: float) -> float:
    """Ширина кадра в метрах на дистанции dist_m."""
    return 2.0 * dist_m * math.tan(math.radians(cfg.fov_x_deg / 2.0))


def bearing_deg(cfg: Config, cx_px: float) -> float:
    """Пеленг центра пятна от оптической оси, градусы. Минус — слева."""
    return math.degrees(math.atan((cx_px - cfg.width_px / 2.0) / focal_px(cfg)))


def sector(cfg: Config, cx_px: float) -> str:
    """Сектор сигнала: 'left' / 'center' / 'right'."""
    b = bearing_deg(cfg, cx_px)
    if b < -cfg.sector_edge_deg:
        return "left"
    if b > cfg.sector_edge_deg:
        return "right"
    return "center"


def est_distance_m(cfg: Config, blob_h_px: float) -> float:
    """Грубая дальность по высоте пятна и принятой высоте зверя.

    Ошибка прямо пропорциональна ошибке высоты: лось вместо оленя —
    дальность занижена почти вдвое, кабан — завышена. Только срочность.
    """
    if blob_h_px <= 0:
        return float("inf")
    return cfg.assumed_animal_h_m * focal_px(cfg) / blob_h_px


def ttc_s(dist_m: float, speed_kmh: float) -> float:
    """Секунд до зверя при постоянной скорости машины."""
    if speed_kmh <= 0:
        return float("inf")
    return dist_m / (speed_kmh / 3.6)


def braking_distance_m(speed_kmh: float, decel_m_s2: float = 3.5,
                       reaction_s: float = 1.0) -> float:
    """Остановочный путь: реакция + торможение.

    decel 3.5 м/с^2 — гружёная фура/скользко, порядок, не норма.
    Легковая на сухом асфальте тормозит заметно короче.
    """
    v = speed_kmh / 3.6
    return v * reaction_s + v * v / (2.0 * decel_m_s2)
