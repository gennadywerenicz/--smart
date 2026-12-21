"""Оптика и параллакс цифрами. Чистая математика, без железа.

Главное честно: точки на двух стёклах, жёстко закреплённых перед
камерой, сами по себе препятствие не обнаруживают и дальность до
него не дают — их картинка постоянна. Они дают три вещи:
1) прицел: известные угловые направления в кадре;
2) свидетеля соосности: пара точек одного луча зрения разойдётся,
   если стёкла/кронштейн повело;
3) свидетеля вибрации: дрожание центроидов точек меряет тряску
   и питает адаптивный шум Калмана.
Дальность дают другие механизмы: расширение пятна (TTC), точка
контакта с землёй и параллакс пятна собственного луча.
"""
import math


def focal_px(width_px: float, fov_deg: float) -> float:
    """Фокусное расстояние в пикселях по ширине кадра и углу зрения."""
    return (width_px / 2.0) / math.tan(math.radians(fov_deg / 2.0))


def object_px(f_px: float, size_m: float, range_m: float) -> float:
    """Размер объекта в пикселях: px = f * размер / дальность."""
    if range_m <= 0:
        raise ValueError("range_m must be > 0")
    return f_px * size_m / range_m


def angular_size_deg(size_m: float, range_m: float) -> float:
    return math.degrees(2.0 * math.atan2(size_m / 2.0, range_m))


def pixel_to_bearing_deg(x_px, y_px, cfg):
    """Пиксель -> пеленг (вправо +, вверх +) через главную точку и f."""
    bx = math.degrees(math.atan2(x_px - cfg.principal_x_px, cfg.focal_px))
    by = math.degrees(math.atan2(cfg.principal_y_px - y_px, cfg.focal_px))
    return bx, by


def bearing_to_pixel(bx_deg, by_deg, cfg):
    x = cfg.principal_x_px + cfg.focal_px * math.tan(math.radians(bx_deg))
    y = cfg.principal_y_px - cfg.focal_px * math.tan(math.radians(by_deg))
    return x, y


def plate_dot_offset_mm(angle_deg: float, plate_m: float) -> float:
    """Смещение точки от оси на стекле, чтобы она лежала на луче angle.

    Пара точек двух стёкол на одном луче: r_b = r_a * L_b / L_a.
    В кадре они совпадают, пока сборка жёсткая и соосная.
    """
    return plate_m * 1000.0 * math.tan(math.radians(angle_deg))


def flex_angle_deg(shift_mm: float, plate_a_m: float, plate_b_m: float) -> float:
    """Угловое расхождение пары точек при боковом сдвиге одного стекла.

    delta ~= s * (1/L_a - 1/L_b). При L=0.18/0.32 м сдвиг 1 мм даёт
    около 0.14 град — измеримо и служит порогом 'кронштейн повело'.
    """
    return math.degrees((shift_mm / 1000.0) * (1.0 / plate_a_m - 1.0 / plate_b_m))


def ground_range_m(camera_height_m: float, depression_deg: float) -> float:
    """Дальность по точке контакта с ровной землёй: Z = h / tan(alpha).

    На 15 м при h=1.1 м alpha всего 4.2 град, поэтому ошибка тангажа
    1 град даёт дальность 12.1..19.7 м. Без IMU и ровной земли это
    грубая зона, не дальномер.
    """
    if depression_deg <= 0.05:
        return float("inf")
    return camera_height_m / math.tan(math.radians(depression_deg))


def beam_parallax_range_m(baseline_m: float, disparity_deg: float) -> float:
    """Дальность по смещению пятна собственного луча в кадре.

    Камера и луч разнесены на baseline; пятно на препятствии видно
    под углом disparity ~= baseline / Z. При базе 0.12 м: 10 м ->
    0.69 град, 20 м -> 0.34 град. Работает, только когда луч уже
    включён и пятно различимо; это уточнение, не первичный детект.
    """
    if disparity_deg <= 0.01:
        return float("inf")
    return baseline_m / math.tan(math.radians(disparity_deg))


def ttc_from_expansion(size_px: float, size_rate_px_s: float) -> float:
    """Время до столкновения по расширению: TTC = размер / скорость роста.

    Не требует знать ни размер препятствия, ни дальность. Требует
    устойчивого измерения размера пятна несколько кадров подряд.
    """
    if size_px <= 0 or size_rate_px_s <= 0:
        return float("inf")
    return size_px / size_rate_px_s


def candela_for_lux(lux: float, range_m: float) -> float:
    """Сила света для освещённости lux на дальности: I = E * Z^2.

    5 люкс на 15 м -> 1125 кд; на 20 м -> 2000 кд; на 25 м -> 3125 кд.
    Это цена дальности для ИК-подсветки и белого пятна одинаково.
    """
    return lux * range_m * range_m
