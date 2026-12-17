"""Vision-адаптер: список объектов и пеленг из геометрии, а не константа.

Детектор подставляется callable: frame -> iterable of dict с ключами
label, score, bbox_xyxy (пиксели) и необязательно track_id. Так каркас
работает и тестируется без весов. Ultralytics подключается опционально
в load_ultralytics() и только если пакет реально установлен.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from edge_ai_base import Detection, ModelAdapter, Observation, Status

Detector = Callable[[Any], Iterable[Mapping[str, Any]]]


class VisionAdapter(ModelAdapter):
    def __init__(
        self,
        detector: Detector,
        *,
        source: str = "camera_front",
        model: str = "vision@dev",
        image_width_px: float,
        horizontal_fov_deg: float,
        min_score: float = 0.0,
    ) -> None:
        super().__init__(source, model)
        if image_width_px <= 0 or not 0 < horizontal_fov_deg < 180:
            raise ValueError("нужны ширина кадра и FOV камеры из калибровки")
        self._detector = detector
        self._width = image_width_px
        self._fov = horizontal_fov_deg
        self._min_score = min_score

    def load(self) -> None:
        # Веса грузит тот, кто создал detector; здесь только готовность.
        self.is_loaded = True

    def sector_from_bbox(self, bbox: tuple[float, float, float, float]) -> float:
        """Пеленг центра рамки: 0 = оптическая ось, плюс = вправо.

        Линейная оценка по FOV годится как сектор, не как точный угол:
        для точного нужна калибровка дисторсии конкретной камеры.
        """
        center_x = (bbox[0] + bbox[2]) / 2.0
        return (center_x / self._width - 0.5) * self._fov

    def predict(self, data: Any, captured_at_ns: int) -> Observation:
        detections = []
        for item in self._detector(data):
            score = float(item["score"])
            if score < self._min_score:
                continue
            bbox = tuple(float(v) for v in item["bbox_xyxy"])
            if len(bbox) != 4:
                raise ValueError("bbox_xyxy должен быть из 4 чисел")
            detections.append(Detection(
                label=str(item["label"]),
                score=score,
                bbox_xyxy=bbox,  # type: ignore[arg-type]
                sector_deg=self.sector_from_bbox(bbox),  # type: ignore[arg-type]
                track_id=item.get("track_id"),
            ))
        # Все объекты, а не boxes[0]: порядок выхода не означает опасность.
        return Observation(
            source=self.source, model=self.model,
            captured_at_ns=captured_at_ns, status=Status.OK,
            detections=tuple(detections),
        )


def load_ultralytics(weights_path: str) -> Detector:
    """Опциональный детектор на Ultralytics YOLO.

    Импорт внутри функции: без пакета остальной каркас работает.
    Возвращает все рамки кадра; сегментационные маски, если нужны,
    разбираются здесь же и кладутся в Detection отдельным полем проекта.
    """
    try:
        from ultralytics import YOLO  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "ultralytics не установлен; подставьте свой detector callable"
        ) from exc

    model = YOLO(weights_path)

    def detect(frame: Any) -> list[dict[str, Any]]:
        result = model(frame, verbose=False)[0]
        out: list[dict[str, Any]] = []
        for box in result.boxes:
            xyxy = [float(v) for v in box.xyxy[0].tolist()]
            out.append({
                "label": str(model.names[int(box.cls[0])]),
                "score": float(box.conf[0]),
                "bbox_xyxy": xyxy,
            })
        return out

    return detect
