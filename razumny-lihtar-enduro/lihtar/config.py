"""Все настройки варианта «два стекла с точками» в одном месте.

Единицы: углы — градусы, время — секунды, расстояния — метры,
если в имени поля не сказано иное (_mm, _px, _deg).
Значения по умолчанию — стартовая точка для стенда, не обещание.
После калибровки конкретной камеры/механики менять здесь, а не в коде.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # --- Кадр детектора (после кропа/даунсемпла, не паспорт сенсора) ---
    width_px: int = 1280
    height_px: int = 720
    # Фокусное расстояние в пикселях кадра детектора.
    # Пример: Module 3 NoIR, полный сенсор 4608 px при FOV 66 град даёт
    # f = 3548 px; центральный кроп и даунсемпл x2 -> f = 1774 px.
    # Проверяется калибровкой по мишени, а не верой в паспорт.
    focal_px: float = 1774.0
    principal_x_px: float = 640.0   # главная точка, калибруется
    principal_y_px: float = 360.0

    # --- Два стекла с точками ---
    plate_a_m: float = 0.180        # ближнее стекло от узловой точки линзы
    plate_b_m: float = 0.320        # дальнее стекло
    dot_angles_deg: tuple = (6.0, 9.0, 12.0)  # кольца точек, только периферия
    dot_mask_radius_px: int = 14    # окрестность точки исключается из детекта

    # --- Коридор движения и детектор без ИИ ---
    corridor_half_deg: float = 11.0     # полуширина коридора у горизонта
    corridor_half_near_deg: float = 16.0  # у нижнего края кадра шире
    diff_threshold_min: float = 16.0    # уровни серого 0..255
    min_blob_area_px: int = 70
    max_blob_area_frac: float = 0.18
    min_blob_w_px: int = 6
    min_blob_h_px: int = 10
    candidate_frames: int = 3       # 3 подтверждения -> трек

    # --- Калман: стабилизация против вибрации ---
    kalman_process_noise: float = 18.0   # град^2/с^3, настройка по логам
    meas_sigma_base_deg: float = 0.35    # базовая ошибка центроида
    gate_sigma: float = 4.0              # отброс выбросов, сигм
    pipeline_latency_s: float = 0.10     # измеряется, не угадывается
    hold_s: float = 0.35                 # держать луч после потери, не дольше

    # --- ПИД удержания луча и серво ---
    pid_kp: float = 0.85
    pid_ki: float = 0.10
    pid_kd: float = 0.015
    pid_out_limit_deg: float = 6.0
    servo_x_limit_deg: float = 25.0
    servo_y_min_deg: float = -12.0
    servo_y_max_deg: float = 2.0    # луч не выше горизонта дороги
    servo_slew_deg_s: float = 140.0
    deadband_deg: float = 0.12      # меньше пятна луча, не дёргаемся

    # --- Луч и дальность ---
    beam_spot_deg: float = 8.0          # широкое пятно: прощает вибрацию
    camera_beam_baseline_m: float = 0.12  # база камера-луч для параллакса
    camera_height_m: float = 1.10
    danger_ttc_s: float = 2.6           # луч включаем при TTC меньше этого
