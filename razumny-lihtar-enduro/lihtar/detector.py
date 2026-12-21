"""Детектор препятствия без ИИ: классическая обработка кадра.

Цепочка: сдвиг прошлого кадра на ego-motion (гироскоп/точки) ->
абсолютная разность -> адаптивный порог по шуму -> маска коридора
движения и окрестностей точек на стёклах -> связные пятна ->
фильтр по размеру/форме -> лучшее пятно по счёту коридора.

Честно: это детектор "что-то контрастное движется/растёт в
коридоре", а не классификатор. Куст, тень, колея и камень для него
похожи. Поэтому луч — дополнительный фонарь опасной зоны, а не
тормоз и не замена основной фаре.
"""
from dataclasses import dataclass

import numpy as np

from .geometry import bearing_to_pixel, pixel_to_bearing_deg


@dataclass
class Detection:
    x_px: float
    y_px: float
    w_px: float
    h_px: float
    area_px: int
    score: float
    bearing_x_deg: float
    bearing_y_deg: float


def shift_frame(frame, dx_px, dy_px):
    """Сдвинуть кадр на целое число пикселей с заполнением краем.

    dx>0 — содержимое едет вправо. Используется для компенсации
    поворота камеры между кадрами по гироскопу: сдвиг = -f * d_угол.
    """
    dx, dy = int(round(dx_px)), int(round(dy_px))
    if dx == 0 and dy == 0:
        return frame
    out = np.pad(frame, ((abs(dy), abs(dy)), (abs(dx), abs(dx))), mode="edge")
    h, w = frame.shape
    y0 = abs(dy) + dy
    x0 = abs(dx) + dx
    return out[y0:y0 + h, x0:x0 + w]


_MASK_CACHE = {}


def _cached_masks(cfg):
    """Маски считаются один раз: на Pi пересчёт каждый кадр убьёт бюджет."""
    key = (cfg.width_px, cfg.height_px, cfg.focal_px, cfg.principal_x_px,
           cfg.principal_y_px, cfg.corridor_half_deg,
           cfg.corridor_half_near_deg, cfg.dot_angles_deg,
           cfg.dot_mask_radius_px)
    if key not in _MASK_CACHE:
        _MASK_CACHE.clear()
        _MASK_CACHE[key] = (_corridor_mask(cfg), _dot_mask(cfg))
    return _MASK_CACHE[key]


def _corridor_mask(cfg):
    """Трапеция коридора: узко у горизонта, шире внизу кадра."""
    ys, xs = np.mgrid[0:cfg.height_px, 0:cfg.width_px]
    frac = ys / max(1, cfg.height_px - 1)          # 0 верх, 1 низ
    half_deg = cfg.corridor_half_deg + frac * (
        cfg.corridor_half_near_deg - cfg.corridor_half_deg)
    half_px = cfg.focal_px * np.tan(np.radians(half_deg))
    mask = np.abs(xs - cfg.principal_x_px) <= half_px
    mask[: int(cfg.height_px * 0.18), :] = False   # небо/дальний фон не цель
    return mask


def _dot_mask(cfg):
    """Окрестности точек на стёклах: их края не должны быть 'препятствием'."""
    ys, xs = np.mgrid[0:cfg.height_px, 0:cfg.width_px]
    mask = np.zeros((cfg.height_px, cfg.width_px), dtype=bool)
    r2 = cfg.dot_mask_radius_px ** 2
    for ang in cfg.dot_angles_deg:
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = bearing_to_pixel(sx * ang, sy * ang * 0.62, cfg)
                mask |= (xs - cx) ** 2 + (ys - cy) ** 2 <= r2
    return mask


def _components(mask):
    """Связные компоненты по ненулевым пикселям (union-find, 4-соседство)."""
    ys, xs = np.nonzero(mask)
    index = {(int(y), int(x)): i for i, (y, x) in enumerate(zip(ys, xs))}
    parent = list(range(len(ys)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for (y, x), i in index.items():
        for nb in ((y, x + 1), (y + 1, x)):
            j = index.get(nb)
            if j is not None:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj
    groups = {}
    for (y, x), i in index.items():
        groups.setdefault(find(i), []).append((y, x))
    return list(groups.values())


def detect(prev_gray, curr_gray, cfg, ego_dx_px=0.0, ego_dy_px=0.0):
    """Лучшее пятно-кандидат или None. Кадры — numpy uint8/float, серые."""
    if prev_gray is None or curr_gray is None:
        return None
    prev = shift_frame(np.asarray(prev_gray, dtype=np.float32), ego_dx_px, ego_dy_px)
    curr = np.asarray(curr_gray, dtype=np.float32)
    diff = np.abs(curr - prev)
    # Адаптивный порог: медиана по выборке + запас; ночью шум выше.
    noise = float(np.median(diff[::4, ::4]))
    thr = max(cfg.diff_threshold_min, noise * 3.0 + 8.0)
    mask = diff >= thr
    corridor, dots = _cached_masks(cfg)
    mask &= corridor
    mask &= ~dots
    if not mask.any():
        return None
    max_area = cfg.max_blob_area_frac * cfg.width_px * cfg.height_px
    best = None
    # Компоненты на маске x2: вчетверо меньше пикселей, центроид
    # для пятна шириной десятки px от этого не страдает.
    for pts in _components(mask[::2, ::2]):
        area = len(pts) * 4
        if area < cfg.min_blob_area_px or area > max_area:
            continue
        arr = np.asarray(pts, dtype=np.float64) * 2.0
        y0, x0 = arr.min(axis=0)
        y1, x1 = arr.max(axis=0)
        w, h = x1 - x0 + 2, y1 - y0 + 2
        if w < cfg.min_blob_w_px or h < cfg.min_blob_h_px:
            continue
        if w > 0.55 * cfg.width_px or h > 0.75 * cfg.height_px:
            continue
        cx, cy = float(arr[:, 1].mean()), float(arr[:, 0].mean())
        bx, by = pixel_to_bearing_deg(cx, cy, cfg)
        # Счёт: ближе к оси коридора и ниже (ближе по земле) — опаснее.
        score = area * (1.0 - min(1.0, abs(bx) / cfg.corridor_half_near_deg)) \
            * (0.4 + 0.6 * cy / cfg.height_px)
        cand = Detection(cx, cy, float(w), float(h), int(area), float(score), bx, by)
        if best is None or cand.score > best.score:
            best = cand
    return best
