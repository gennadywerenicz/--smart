"""Детектор тёплого пятна без ИИ.

Кадр — список строк температур (или серых уровней). Фон кадра —
медиана: ночью зимой фон холодный, зверь тёплый, контраст большой.
Пятно — связная область выше фона на delta_above_bg, с фильтрами
по площади и пропорциям. Никакой нейросети: порог, связность, форма.
"""
from dataclasses import dataclass

from .config import Config


@dataclass
class Blob:
    cx: float          # центроид, пиксели
    cy: float
    w: int             # габарит пятна, пиксели
    h: int
    area: int          # площадь, пиксели
    peak_excess: float  # максимум над фоном
    mean_excess: float  # среднее над фоном


def _median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def detect(frame, cfg: Config):
    """Найти тёплые пятна в кадре. Возвращает список Blob, крупные первыми."""
    h = len(frame)
    if h == 0:
        return []
    w = len(frame[0])
    # Фон по подвыборке: медиана устойчива к самому зверю и выхлопу.
    sample = [frame[y][x] for y in range(0, h, 4) for x in range(0, w, 4)]
    bg = _median(sample)
    thr = bg + cfg.delta_above_bg
    top_row = int(h * cfg.top_exclude_frac)

    seen = [bytearray(w) for _ in range(h)]
    blobs = []
    max_area = cfg.max_blob_area_frac * w * h
    for y0 in range(top_row, h):
        row = frame[y0]
        for x0 in range(w):
            if seen[y0][x0] or row[x0] < thr:
                continue
            # Заливка связной области (4-соседство), стеком, без рекурсии.
            stack = [(x0, y0)]
            seen[y0][x0] = 1
            area = 0
            sx = sy = 0.0
            minx = maxx = x0
            miny = maxy = y0
            peak = 0.0
            total = 0.0
            while stack:
                x, y = stack.pop()
                excess = frame[y][x] - bg
                area += 1
                sx += x
                sy += y
                total += excess
                if excess > peak:
                    peak = excess
                if x < minx:
                    minx = x
                elif x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                elif y > maxy:
                    maxy = y
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if (0 <= nx < w and top_row <= ny < h
                            and not seen[ny][nx] and frame[ny][nx] >= thr):
                        seen[ny][nx] = 1
                        stack.append((nx, ny))
            bw = maxx - minx + 1
            bh = maxy - miny + 1
            if area < cfg.min_blob_area_px or area > max_area:
                continue
            if bw < cfg.min_blob_w_px or bh < cfg.min_blob_h_px:
                continue
            aspect = bw / bh
            if aspect < cfg.min_aspect or aspect > cfg.max_aspect:
                continue
            blobs.append(Blob(cx=sx / area, cy=sy / area, w=bw, h=bh,
                              area=area, peak_excess=peak,
                              mean_excess=total / area))
    blobs.sort(key=lambda b: b.area, reverse=True)
    return blobs
