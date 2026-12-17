"""Калман по пеленгу одной оси: состояние [угол град, скорость град/с].
Измерения приходят с метками времени кадра; предсказание - на момент
исполнения привода, то есть на измеренную задержку конвейера вперёд."""


class BearingKalman:
    def __init__(self, process_noise=30.0, meas_noise_deg=0.4):
        self.q = process_noise          # град^2/с^3, настройка по логам стенда
        self.r = meas_noise_deg ** 2
        self.x = None                   # [angle, rate]
        self.p = None                   # ковариация 2x2 списком
        self.t = None

    def reset(self):
        self.x = self.p = self.t = None

    def update(self, angle_deg, t):
        if self.x is None:
            self.x = [angle_deg, 0.0]
            self.p = [[4.0, 0.0], [0.0, 100.0]]
            self.t = t
            return angle_deg
        dt = max(0.0, t - self.t)
        self.t = t
        # Предсказание к моменту измерения
        a, v = self.x
        a = a + v * dt
        p = self.p
        p00 = p[0][0] + 2 * dt * p[0][1] + dt * dt * p[1][1] + self.q * dt ** 3 / 3
        p01 = p[0][1] + dt * p[1][1] + self.q * dt ** 2 / 2
        p11 = p[1][1] + self.q * dt
        # Коррекция
        s = p00 + self.r
        k0, k1 = p00 / s, p01 / s
        innov = angle_deg - a
        self.x = [a + k0 * innov, v + k1 * innov]
        self.p = [[(1 - k0) * p00, (1 - k0) * p01],
                  [p01 - k1 * p00, p11 - k1 * p01]]
        return self.x[0]

    def predict(self, t):
        """Угол и скорость пеленга на момент t (исполнение серво)."""
        if self.x is None:
            return None
        dt = max(0.0, t - self.t)
        return self.x[0] + self.x[1] * dt, self.x[1]
