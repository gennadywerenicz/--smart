"""ПИД удержания луча на препятствии, в градусах.

Вход — ошибка пеленга (цель минус текущая ось луча), выход —
поправка угла серво. Основная работа — feedforward по скорости
пеленга от Калмана в контроллере; ПИД только дорабатывает ошибку.
Обязательны: насыщение выхода, anti-windup, ограничение интеграла.
Производная считается по ошибке и потому чувствительна к шуму
центроида: kd малый, при тряске уменьшать первым.
"""


class PID:
    def __init__(self, kp=0.85, ki=0.10, kd=0.015, out_limit_deg=6.0):
        self.kp, self.ki, self.kd = float(kp), float(ki), float(kd)
        self.limit = float(out_limit_deg)
        self.integral = 0.0
        self.prev_err = None
        self.prev_t = None

    def reset(self):
        self.integral = 0.0
        self.prev_err = self.prev_t = None

    def compute(self, err_deg, t):
        err = float(err_deg)
        if self.prev_t is None:
            self.prev_t, self.prev_err = t, err
            return self._clamp(self.kp * err)
        dt = max(1e-3, t - self.prev_t)
        deriv = (err - self.prev_err) / dt
        self.prev_t, self.prev_err = t, err
        out = self.kp * err + self.ki * self.integral + self.kd * deriv
        if abs(out) < self.limit:   # anti-windup: в насыщении не копим
            self.integral += err * dt
            self.integral = max(-30.0, min(30.0, self.integral))
            out = self.kp * err + self.ki * self.integral + self.kd * deriv
        return self._clamp(out)

    def _clamp(self, v):
        return max(-self.limit, min(self.limit, v))
