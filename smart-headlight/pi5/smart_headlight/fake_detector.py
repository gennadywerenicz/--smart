"""Фейковый детектор для тестов и симуляции без камеры и модели.
Настоящий детектор обязан возвращать те же Detection с меткой времени кадра
и честным статусом канала; пустой список при отказе камеры запрещён -
отказ должен быть отдельным состоянием в вызывающем коде."""
import math

from .control import Detection


def moving_target(t, speed_m_s=5.5, lateral_m=0.6, start_z_m=12.0):
    """Препятствие с боковым смещением, велосипед приближается."""
    z = start_z_m - speed_m_s * t
    if z < 1.0:
        return []
    bearing = math.degrees(math.atan2(lateral_m, z))
    return [Detection(track_id=1, label="armatura",
                      bearing_x_deg=bearing, bearing_y_deg=-3.0,
                      dist_zone_m=z, t_frame=t)]
