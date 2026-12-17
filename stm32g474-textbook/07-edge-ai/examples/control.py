"""Слой решения: опасность по дальности/TTC и свежести, а не по score.

Это не ИИ-модель, а проверяемые правила с приоритетами, гистерезисом и
безопасным отказом. Отказ канала даёт DEGRADED, а не "чисто".
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from edge_ai_base import Observation, Status


class Danger(Enum):
    CLEAR = 0      # все каналы свежие и препятствий в зоне нет
    ATTENTION = 1
    STOP = 2
    DEGRADED = 3   # канал молчит/устарел/ошибка: не измеряется


@dataclass(frozen=True)
class Decision:
    danger: Danger
    reason: str
    action: str  # "none", "warn", "stop", "report_degraded"


class DecisionLayer:
    """Пороги задаёт проект по цене ошибки; значения ниже — пример."""

    def __init__(
        self,
        *,
        max_age_ms: float = 300.0,
        stop_range_m: float = 0.5,
        warn_range_m: float = 2.0,
        stop_ttc_s: float = 1.0,
        warn_ttc_s: float = 3.0,
        release_frames: int = 3,
    ) -> None:
        self.max_age_ms = max_age_ms
        self.stop_range_m = stop_range_m
        self.warn_range_m = warn_range_m
        self.stop_ttc_s = stop_ttc_s
        self.warn_ttc_s = warn_ttc_s
        self.release_frames = release_frames
        self._stop_latched = False
        self._clear_streak = 0

    def decide(
        self,
        observations: Iterable[Observation],
        *,
        now_ns: int,
        closing_speed_mps: dict[str, float] | None = None,
    ) -> Decision:
        """closing_speed_mps: скорость сближения по источнику, если измерена.

        TTC считается только когда есть дальность и скорость сближения;
        без них опасность по одному score не выдумывается.
        """
        speeds = closing_speed_mps or {}
        worst = Danger.CLEAR
        reason = "препятствий в зоне нет"

        for obs in observations:
            if obs.status is not Status.OK or not obs.is_fresh(
                now_ns, self.max_age_ms
            ):
                return self._latch(Decision(
                    Danger.DEGRADED,
                    f"канал {obs.source}: {obs.status.value}, "
                    f"возраст {obs.age_ms(now_ns):.0f} мс",
                    "report_degraded",
                ))
            for det in obs.detections:
                if det.range_m is None:
                    continue  # класс без дальности опасности не задаёт
                # Неопределённость дальности работает в сторону безопасности.
                near = det.range_m - (det.range_sigma_m or 0.0)
                speed = speeds.get(obs.source, 0.0)
                ttc = near / speed if speed > 0 else None
                if near <= self.stop_range_m or (
                    ttc is not None and ttc <= self.stop_ttc_s
                ):
                    worst, reason = Danger.STOP, (
                        f"{det.label} {near:.2f} м, источник {obs.source}"
                    )
                elif worst is Danger.CLEAR and (
                    near <= self.warn_range_m
                    or (ttc is not None and ttc <= self.warn_ttc_s)
                ):
                    worst, reason = Danger.ATTENTION, (
                        f"{det.label} {near:.2f} м, источник {obs.source}"
                    )

        action = {
            Danger.CLEAR: "none",
            Danger.ATTENTION: "warn",
            Danger.STOP: "stop",
            Danger.DEGRADED: "report_degraded",
        }[worst]
        return self._latch(Decision(worst, reason, action))

    def _latch(self, decision: Decision) -> Decision:
        """Гистерезис STOP: отпускать только после серии чистых кадров."""
        if decision.danger is Danger.STOP:
            self._stop_latched = True
            self._clear_streak = 0
            return decision
        if decision.danger is Danger.DEGRADED:
            # Отказ канала не прятать за удержанным STOP: стоп остаётся
            # защёлкнутым, но наружу выходит именно деградация.
            self._clear_streak = 0
            return decision
        if self._stop_latched:
            if decision.danger is Danger.CLEAR:
                self._clear_streak += 1
                if self._clear_streak >= self.release_frames:
                    self._stop_latched = False
                    self._clear_streak = 0
                    return decision
            else:
                self._clear_streak = 0
            return Decision(Danger.STOP, "STOP удерживается гистерезисом", "stop")
        return decision
