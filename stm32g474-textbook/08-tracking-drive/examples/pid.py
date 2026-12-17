"""PID в градусах: вход - ошибка пеленга, выход - поправка угла серво.
Насыщение и anti-windup обязательны; основная работа - feedforward
по скорости пеленга от Калмана, PID только дорабатывает."""


class PID:
    def __init__(self, kp=0.7, ki=0.05, kd=0.02, out_limit_deg=8.0):
        self.kp, self.ki, self.kd = kp, ki, kd
        self.limit = out_limit_deg
        self.integral = 0.0
        self.prev_err = None
        self.prev_t = None

    def reset(self):
        self.integral = 0.0
        self.prev_err = self.prev_t = None

    def compute(self, err_deg, t):
        if self.prev_t is None:
            self.prev_t, self.prev_err = t, err_deg
            return max(-self.limit, min(self.limit, self.kp * err_deg))
        dt = max(1e-3, t - self.prev_t)
        deriv = (err_deg - self.prev_err) / dt
        self.prev_t, self.prev_err = t, err_deg
        out = self.kp * err_deg + self.ki * self.integral + self.kd * deriv
        if abs(out) < self.limit:      # anti-windup: не копим в насыщении
            self.integral += err_deg * dt
            self.integral = max(-50.0, min(50.0, self.integral))
        return max(-self.limit, min(self.limit, out))
