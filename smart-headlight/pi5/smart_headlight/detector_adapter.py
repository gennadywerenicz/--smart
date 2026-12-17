"""Адаптер детектора финальной версии.

Камера picamera2 и модель ultralytics подключаются лениво: на CF54
и в тестах модуль импортируется без них. Без весов модели адаптер
честно поднимает DetectorUnavailable, а не возвращает пустой список
как «чисто». Рамка переводится в пеленг через FOV; дистанция только
грубая зона по высоте рамки, не дальномер.
"""
import math
import os

from . import config as C
from .control import Detection


class DetectorUnavailable(RuntimeError):
    pass


def px_to_bearing(cx, cy):
    """Пиксель центра цели -> пеленг град относительно оси камеры."""
    bx = (cx / C.CAM_WIDTH - 0.5) * C.CAM_FOV_X_DEG
    by = (0.5 - cy / C.CAM_HEIGHT) * C.CAM_FOV_Y_DEG
    return bx, by


def dist_zone(bbox_h_px):
    frac = bbox_h_px / C.CAM_HEIGHT
    for threshold, zone in C.DIST_ZONE_BY_BBOX_H:
        if frac >= threshold:
            return zone
    return C.DIST_ZONE_BY_BBOX_H[-1][1]


def boxes_to_detections(boxes, t_frame):
    """boxes: iterable dict label/conf/x1/y1/x2/y2/track_id."""
    out = []
    for b in boxes:
        if b["label"] not in C.TARGET_LABELS or b["conf"] < C.MODEL_CONF:
            continue
        cx = (b["x1"] + b["x2"]) / 2.0
        cy = (b["y1"] + b["y2"]) / 2.0
        bx, by = px_to_bearing(cx, cy)
        out.append(Detection(
            track_id=int(b.get("track_id", -1)), label=b["label"],
            bearing_x_deg=bx, bearing_y_deg=by,
            dist_zone_m=dist_zone(abs(b["y2"] - b["y1"])),
            t_frame=t_frame))
    return out


class PiDetector:
    """Camera Module 3 NoIR + модель с трекингом на Pi 5."""

    def __init__(self, model_path=None):
        self.model_path = model_path or C.MODEL_PATH
        self.model = None
        self.camera = None

    def load(self):
        if not os.path.exists(self.model_path):
            raise DetectorUnavailable(
                f"нет весов модели: {self.model_path}; обучить и "
                "положить файл, без него луч не включаем")
        try:
            from picamera2 import Picamera2
            from ultralytics import YOLO
        except ImportError as exc:
            raise DetectorUnavailable(
                f"нет picamera2/ultralytics на этой машине: {exc}") from exc
        self.model = YOLO(self.model_path)
        self.camera = Picamera2()
        cfg = self.camera.create_video_configuration(
            main={"size": (C.CAM_WIDTH, C.CAM_HEIGHT), "format": "RGB888"})
        self.camera.configure(cfg)
        self.camera.start()
        return self

    def detect(self, t_frame):
        if self.model is None or self.camera is None:
            raise DetectorUnavailable("детектор не загружен")
        frame = self.camera.capture_array()
        result = self.model.track(frame, imgsz=C.CAM_WIDTH,
                                  conf=C.MODEL_CONF, persist=True,
                                  verbose=False)[0]
        boxes = []
        if result.boxes is not None:
            for box in result.boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                boxes.append({
                    "label": self.model.names[int(box.cls[0])],
                    "conf": float(box.conf[0]),
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                    "track_id": int(box.id[0]) if box.id is not None else -1,
                })
        return boxes_to_detections(boxes, t_frame)

    def close(self):
        if self.camera is not None:
            self.camera.stop()
            self.camera = None
