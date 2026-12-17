# Все настройки финальной версии в одном месте.
# Углы в градусах, время в секундах, дистанции в метрах.

# Camera Module 3 NoIR стандартная: вход детектора 1280 по ширине,
# иначе арматура 12 мм на 5 м меньше двух пикселей.
CAM_WIDTH = 1280
CAM_HEIGHT = 720
CAM_FOV_X_DEG = 66.0   # уточнить калибровкой конкретной камеры
CAM_FOV_Y_DEG = 41.0

# Калибровка пятна луча в пикселях на двух дистанциях (параллакс).
# Значения ниже заглушки центра; заполнить на стенде 2 м и 5 м.
BEAM_SPOT_PX_NEAR = (640.0, 360.0)
BEAM_SPOT_PX_FAR = (640.0, 360.0)
DIST_NEAR_M = 2.0
DIST_FAR_M = 8.0

SERVO_X_LIMIT_DEG = 40.0
SERVO_Y_LIMIT_DEG = 15.0
BEAM_Y_MAX_DEG = 2.0    # луч не выше горизонта дороги

PIPELINE_LATENCY_S = 0.09  # измеряется на стенде, не угадывается
TRACK_LOST_S = 0.25
STALE_FRAME_S = 0.20
CORRIDOR_HALF_DEG = 12.0

# Детектор: веса обученной модели, пока отсутствуют.
MODEL_PATH = "models/headlight.pt"
MODEL_CONF = 0.45
TARGET_LABELS = ("armatura", "luke", "yama", "stolb", "chelovek")
# Грубая зона дистанции по высоте рамки: только зона с
# неопределённостью для выбора цели, не дальномер и не обещание.
DIST_ZONE_BY_BBOX_H = ((0.30, 2.5), (0.15, 4.0), (0.07, 6.0), (0.0, 9.0))

UART_PORT = "/dev/serial0"
UART_BAUD = 115200
COMMAND_HZ = 25.0       # heartbeat и команды G474, watchdog 300 мс
