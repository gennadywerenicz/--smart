"""Трекинг цветного пятна без ИИ: HSV + маска + компоненты.

Верхний уровень (ПК/одноплатник). Тот же алгоритм на G474 - blob_tracker.c
рядом. Чистая логика состояний вынесена из OpenCV, чтобы тестировалась без
камеры и без cv2: test_opencv_logic.py.

Запуск с камерой: python3 opencv_hsv_tracker.py
Нужен opencv-python. Пороги калибруются под свою камеру и свет, см. README
модуля: автоэкспозицию и баланс белого после калибровки зафиксировать.
"""

# Диапазоны красного в HSV OpenCV: H 0..179, красный на обоих концах шкалы.
# S и V снизу отрезают серое и тёмное, где оттенок шумит.
RED_RANGES = (
    ((0, 90, 60), (10, 255, 255)),
    ((170, 90, 60), (179, 255, 255)),
)


class TrackState:
    """Захват/потеря с гистерезисом по площади и подтверждением кадрами.

    Та же логика, что в blob_tracker.c: acquire строже keep, потеря после
    lost_frames пропусков, состояние LOST - один кадр, дальше NO_TARGET.
    """

    NO_TARGET = "no_target"
    ACQUIRING = "acquiring"
    TRACKING = "tracking"
    LOST = "lost"

    def __init__(self, min_area_acquire=500, min_area_keep=250,
                 acquire_frames=2, lost_frames=5):
        self.min_area_acquire = min_area_acquire
        self.min_area_keep = min_area_keep
        self.acquire_frames = acquire_frames
        self.lost_frames = lost_frames
        self.state = self.NO_TARGET
        self.hit_streak = 0
        self.miss_count = 0

    @property
    def min_area(self):
        if self.state in (self.TRACKING, self.ACQUIRING):
            return self.min_area_keep
        return self.min_area_acquire

    def update(self, found):
        if found:
            self.miss_count = 0
            if self.state == self.TRACKING:
                pass
            else:
                self.hit_streak += 1
                self.state = (self.TRACKING
                              if self.hit_streak >= self.acquire_frames
                              else self.ACQUIRING)
        else:
            self.hit_streak = 0
            if self.state in (self.TRACKING, self.ACQUIRING):
                self.miss_count += 1
                if self.miss_count >= self.lost_frames:
                    self.state = self.LOST
                    self.miss_count = 0
            elif self.state == self.LOST:
                self.state = self.NO_TARGET
        return self.state


def choose_component(components, last_center=None, gate_radius=None):
    """Выбрать компоненту: список словарей area/cx/cy.

    Без прошлого центра - самая большая. С центром и воротами кандидаты вне
    ворот отбрасываются, внутри ближе к центру - лучше: чужое большое пятно
    сбоку не уводит трек. Возвращает компоненту или None.
    """
    best = None
    best_score = None
    for comp in components:
        score = float(comp["area"])
        if last_center is not None and gate_radius:
            dx = comp["cx"] - last_center[0]
            dy = comp["cy"] - last_center[1]
            dist2 = dx * dx + dy * dy
            if dist2 > gate_radius * gate_radius:
                continue
            score /= 1.0 + dist2 / (gate_radius * gate_radius)
        if best is None or score > best_score:
            best, best_score = comp, score
    return best


def ema(y, x, alpha):
    """Экспоненциальное сглаживание. Это не Калман: нет скорости и
    предсказания, есть запаздывание ~(1-alpha)/alpha кадров на рампе.
    Нужен прогноз на задержку - модуль 08."""
    return y + alpha * (x - y)


def find_red_components(frame_bgr):
    """Кадр BGR -> список компонент красного: area/cx/cy/bbox.

    Маски двух диапазонов объединяются bitwise_or, НЕ сложением: 255+255 в
    uint8 переполняется в 254, и пиксель на стыке диапазонов выпадает.
    Центр - моменты маски компоненты (connectedComponentsWithStats даёт
    центроид по пикселям), а не моменты контура: контурные моменты считают
    площадь полигона границы, для рваного пятна это другой центр.
    """
    import cv2
    import numpy as np

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = None
    for lower, upper in RED_RANGES:
        part = cv2.inRange(hsv, np.array(lower), np.array(upper))
        mask = part if mask is None else cv2.bitwise_or(mask, part)
    # Морфология: ядро подбирается под размер пятна и шум. Слишком большое
    # ядро съест тонкий объект; OPEN против крошек, CLOSE против дырок.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    count, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8)
    components = []
    for i in range(1, count):  # 0 - фон
        x, y, w, h, area = stats[i]
        components.append({
            "area": int(area),
            "cx": float(centroids[i][0]),
            "cy": float(centroids[i][1]),
            "bbox": (int(x), int(y), int(w), int(h)),
        })
    return components, mask


def main():
    import cv2

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    # После калибровки порогов зафиксировать экспозицию и баланс белого,
    # иначе камера сама уведёт цвета из диапазонов. Значения и поддержка
    # зависят от камеры: проверять, что set реально применился.
    # cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)  # ручной режим, зависит от драйвера
    # cap.set(cv2.CAP_PROP_AUTO_WB, 0)

    state = TrackState()
    last_center = None
    smooth = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        components, mask = find_red_components(frame)
        components = [c for c in components if c["area"] >= state.min_area]
        gate = 120 if state.state == TrackState.TRACKING else None
        comp = choose_component(components, last_center, gate)
        state.update(comp is not None)
        if comp is not None:
            last_center = (comp["cx"], comp["cy"])
            smooth = last_center if smooth is None else (
                ema(smooth[0], comp["cx"], 0.4),
                ema(smooth[1], comp["cy"], 0.4))
            cv2.circle(frame, (int(smooth[0]), int(smooth[1])), 8, (0, 255, 0), 2)
            err_x = smooth[0] - frame.shape[1] / 2
            err_y = smooth[1] - frame.shape[0] / 2
            print(f"{state.state} err_x={err_x:.0f} err_y={err_y:.0f} "
                  f"area={comp['area']}")
        elif state.state in (TrackState.LOST, TrackState.NO_TARGET):
            last_center = None
            smooth = None
            print(state.state)
        cv2.imshow("frame", frame)
        cv2.imshow("mask", mask)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
