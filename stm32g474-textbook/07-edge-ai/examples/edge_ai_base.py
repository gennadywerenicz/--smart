"""Базовый контракт Edge AI: модель возвращает наблюдения, не приказы.

Один интерфейс для vision, audio и датчиков. Опасность и действие считает
отдельный слой решения (control.py) по дальности, TTC и свежести данных.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

SCHEMA = "edge-ai/1"


class Status(Enum):
    OK = "ok"                    # вход был, модель отработала
    NO_DATA = "no_data"          # вход не пришёл; это НЕ "чисто"
    BAD_INPUT = "bad_input"      # темно, шум, перегруз, расфокус
    MODEL_ERROR = "model_error"  # исключение, битая модель, нет памяти


@dataclass(frozen=True)
class Detection:
    label: str
    score: float  # оценка модели; не вероятность опасности
    bbox_xyxy: tuple[float, float, float, float] | None = None
    sector_deg: float | None = None       # пеленг, только если измерен
    range_m: float | None = None          # только от дальномера/трекинга
    range_sigma_m: float | None = None    # неопределённость дальности
    track_id: int | None = None


@dataclass(frozen=True)
class Observation:
    source: str                  # "camera_front", "mic", "ultrasound"
    model: str                   # имя и версия: "yolo-seg@2026-12-17"
    captured_at_ns: int          # время захвата входа, монотонные часы
    status: Status
    detections: tuple[Detection, ...] = ()
    schema: str = SCHEMA
    input_quality: float | None = None   # 0..1, если измеряется честно
    latency_ms: float | None = None
    detail: str = ""             # причина отказа, без персональных данных

    def age_ms(self, now_ns: int) -> float:
        return (now_ns - self.captured_at_ns) / 1e6

    def is_fresh(self, now_ns: int, max_age_ms: float) -> bool:
        return 0 <= self.age_ms(now_ns) <= max_age_ms


class ModelAdapter(ABC):
    """Адаптер одной модели. Подкласс реализует load() и predict()."""

    def __init__(self, source: str, model: str) -> None:
        self.source = source
        self.model = model
        self.is_loaded = False

    @abstractmethod
    def load(self) -> None:
        """Загрузить веса/runtime. Вызывается один раз при старте."""

    @abstractmethod
    def predict(self, data: Any, captured_at_ns: int) -> Observation:
        """Обработать один вход, захваченный в captured_at_ns."""

    def predict_timed(self, data: Any, captured_at_ns: int) -> Observation:
        """predict с замером latency и перехватом исключений в статус.

        Исключение модели не должно ронять главный цикл и не должно
        выглядеть как "ничего не найдено": это MODEL_ERROR.
        """
        start = time.monotonic_ns()
        try:
            if data is None:
                return Observation(
                    source=self.source, model=self.model,
                    captured_at_ns=captured_at_ns, status=Status.NO_DATA,
                    detail="input is None",
                )
            obs = self.predict(data, captured_at_ns)
        except Exception as exc:  # граница адаптера: статус, а не падение
            return Observation(
                source=self.source, model=self.model,
                captured_at_ns=captured_at_ns, status=Status.MODEL_ERROR,
                latency_ms=(time.monotonic_ns() - start) / 1e6,
                detail=f"{type(exc).__name__}: {exc}",
            )
        return replace(obs, latency_ms=(time.monotonic_ns() - start) / 1e6)

    def health_check(self, probe_data: Any) -> bool:
        """Проверка тестовым выводом, а не флагом is_loaded."""
        if not self.is_loaded:
            return False
        obs = self.predict_timed(probe_data, time.monotonic_ns())
        return obs.status is Status.OK
