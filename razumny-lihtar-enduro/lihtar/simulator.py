"""Синтетические кадры для тестов без железа.

Сцена: градиент земли, тёмное препятствие заданной ширины на
заданной дальности и пеленге, точки на стёклах по периферии,
вибрационный сдвиг всего кадра и шум. Это проверка алгоритма и
контура, а не доказательство дальности на настоящей дороге.
"""
import numpy as np

from .geometry import bearing_to_pixel, object_px


def make_frame(cfg, range_m=15.0, bearing_x_deg=2.0, obstacle_w_m=0.30,
               obstacle_h_m=0.60, vib_dx_px=0.0, vib_dy_px=0.0,
               contrast=70, noise=4.0, seed=0):
    rng = np.random.default_rng(seed)
    ys = np.linspace(0, 1, cfg.height_px, dtype=np.float32)[:, None]
    frame = np.repeat(55 + 45 * ys, cfg.width_px, axis=1).astype(np.float32)
    # Текстура земли: статичный шум, сдвигается вместе с вибрацией ниже.
    frame += rng.normal(0, 2.0, frame.shape).astype(np.float32)
    # Препятствие: тёмный прямоугольник, низ на уровне земли кадра.
    w = max(2.0, object_px(cfg.focal_px, obstacle_w_m, range_m))
    h = max(3.0, object_px(cfg.focal_px, obstacle_h_m, range_m))
    cx, cy = bearing_to_pixel(bearing_x_deg, -2.0, cfg)
    x0, x1 = int(cx - w / 2), int(cx + w / 2)
    y1 = int(cy + h / 2)
    y0 = int(y1 - h)
    x0c, x1c = max(0, x0), min(cfg.width_px, x1)
    y0c, y1c = max(0, y0), min(cfg.height_px, y1)
    if x1c > x0c and y1c > y0c:
        frame[y0c:y1c, x0c:x1c] -= contrast
    # Точки на стёклах: яркие кружки по периферии, центр свободен.
    for ang in cfg.dot_angles_deg:
        for sx in (-1, 1):
            for sy in (-1, 1):
                px, py = bearing_to_pixel(sx * ang, sy * ang * 0.62, cfg)
                x0, x1 = max(0, int(px) - 6), min(cfg.width_px, int(px) + 7)
                y0, y1 = max(0, int(py) - 6), min(cfg.height_px, int(py) + 7)
                yy, xx = np.mgrid[y0:y1, x0:x1]
                sub = frame[y0:y1, x0:x1]
                sub[(xx - px) ** 2 + (yy - py) ** 2 <= 36] = 230
    if vib_dx_px or vib_dy_px:
        from .detector import shift_frame
        frame = shift_frame(frame, vib_dx_px, vib_dy_px)
    frame += rng.normal(0, noise, frame.shape).astype(np.float32)
    return np.clip(frame, 0, 255).astype(np.uint8)
