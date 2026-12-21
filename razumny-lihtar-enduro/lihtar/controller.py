"""Контроллер удержания луча: конечный автомат + Калман + ПИД.

Состояния: SEARCH -> CANDIDATE -> TRACK -> HOLD -> SEARCH.
Луч включён только в TRACK и коротком HOLD при живом треке.
Потеря дольше hold_s, выбросы Калмана подряд или цель вне лимитов
серво -> луч выкл, серво плавно в центр. Основной свет мотоцикла
этим контроллером не управляется вообще.
"""
from enum import Enum

from .kalman import BearingKalman
from .pid import PID


class State(Enum):
    SEARCH = "search"
    CANDIDATE = "candidate"
    TRACK = "track"
    HOLD = "hold"


class Controller:
    def __init__(self, cfg):
        self.cfg = cfg
        self.kx = BearingKalman(cfg.kalman_process_noise, cfg.gate_sigma)
        self.ky = BearingKalman(cfg.kalman_process_noise, cfg.gate_sigma)
        self.pidx = PID(cfg.pid_kp, cfg.pid_ki, cfg.pid_kd, cfg.pid_out_limit_deg)
        self.pidy = PID(cfg.pid_kp, cfg.pid_ki, cfg.pid_kd, cfg.pid_out_limit_deg)
        self.state = State.SEARCH
        self.candidate_count = 0
        self.last_seen_t = None
        self.servo_x = 0.0
        self.servo_y = 0.0
        self.prev_cmd_t = None
        self.size_hist = []      # (t, sqrt(area)) для TTC по расширению

    def _reset_track(self):
        self.kx.reset()
        self.ky.reset()
        self.pidx.reset()
        self.pidy.reset()
        self.candidate_count = 0
        self.size_hist = []
        self.state = State.SEARCH

    def ttc_s(self):
        """TTC по расширению пятна; inf, если данных мало или не растёт."""
        if len(self.size_hist) < 4:
            return float("inf")
        (t0, s0), (t1, s1) = self.size_hist[0], self.size_hist[-1]
        if t1 - t0 < 0.15 or s1 <= s0:
            return float("inf")
        return s1 / ((s1 - s0) / (t1 - t0))

    def update(self, detection, t, dot_jitter_deg=0.0):
        """Один шаг. detection — Detection или None, t — секунды.

        dot_jitter_deg — измеренное дрожание точек на стёклах: чем
        сильнее тряска, тем больше шум измерения Калмана и тем
        спокойнее луч. Возвращает dict команды серво/луча.
        """
        cfg = self.cfg
        accepted = False
        if detection is not None:
            sigma = cfg.meas_sigma_base_deg + 1.5 * abs(dot_jitter_deg)
            # Маленькое далёкое пятно меряется грубее большого близкого.
            if detection.area_px < 300:
                sigma += 0.25
            ok_x = self.kx.update(detection.bearing_x_deg, t, sigma)
            ok_y = self.ky.update(detection.bearing_y_deg, t, sigma)
            accepted = ok_x and ok_y
            if accepted:
                self.last_seen_t = t
                self.candidate_count += 1
                # Размер для TTC — по рамке пятна, не по площади разности:
                # площадь кольца разности растёт не как размер объекта.
                self.size_hist.append(
                    (t, (detection.w_px * detection.h_px) ** 0.5))
                self.size_hist = [p for p in self.size_hist if t - p[0] <= 1.0]
                if self.candidate_count >= cfg.candidate_frames:
                    self.state = State.TRACK
                elif self.state == State.SEARCH:
                    self.state = State.CANDIDATE
        if not accepted:
            self.kx.coast(t)
            self.ky.coast(t)
            if self.state == State.TRACK:
                self.state = State.HOLD
            elif self.state == State.CANDIDATE:
                self.candidate_count = max(0, self.candidate_count - 1)
                if self.candidate_count == 0:
                    self._reset_track()
            if (self.last_seen_t is not None
                    and t - self.last_seen_t > cfg.hold_s):
                self._reset_track()

        beam_on = False
        target_x, target_y = 0.0, 0.0
        if self.state in (State.TRACK, State.HOLD) and self.kx.ready:
            # Предсказание к моменту исполнения серво.
            px, vx = self.kx.predict(t + cfg.pipeline_latency_s)
            py, vy = self.ky.predict(t + cfg.pipeline_latency_s)
            err_x = px - self.servo_x
            err_y = py - self.servo_y
            if abs(err_x) < cfg.deadband_deg:
                err_x = 0.0
            if abs(err_y) < cfg.deadband_deg:
                err_y = 0.0
            # Feedforward по скорости пеленга + ПИД по ошибке.
            target_x = self.servo_x + vx * cfg.pipeline_latency_s \
                + self.pidx.compute(err_x, t)
            target_y = self.servo_y + vy * cfg.pipeline_latency_s \
                + self.pidy.compute(err_y, t)
            # Подтверждённый трек в коридоре подсвечиваем сразу: TTC по
            # расширению на первых кадрах ещё неизвестен, а ждать его —
            # потерять метры. TTC остаётся мерой срочности для лога и
            # возможной яркости. HOLD держит луч только hold_s.
            beam_on = True

        # Лимиты и скорость серво — всегда, в любом состоянии.
        target_x = max(-cfg.servo_x_limit_deg,
                       min(cfg.servo_x_limit_deg, target_x))
        target_y = max(cfg.servo_y_min_deg, min(cfg.servo_y_max_deg, target_y))
        if self.prev_cmd_t is not None:
            dt = max(0.0, t - self.prev_cmd_t)
            step = cfg.servo_slew_deg_s * dt
            target_x = self.servo_x + max(-step, min(step, target_x - self.servo_x))
            target_y = self.servo_y + max(-step, min(step, target_y - self.servo_y))
        self.prev_cmd_t = t
        self.servo_x, self.servo_y = target_x, target_y
        return {
            "state": self.state.value,
            "servo_x_deg": round(self.servo_x, 3),
            "servo_y_deg": round(self.servo_y, 3),
            "beam_on": bool(beam_on),
            "ttc_s": self.ttc_s(),
            "accepted": accepted,
        }
