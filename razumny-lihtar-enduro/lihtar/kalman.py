"""Калман по пеленгу одной оси: состояние [угол град, скорость град/с].

Стабилизация против вибрации эндуро делается тремя вещами вместе:
1) шум измерения R адаптивный: растёт с дрожанием точек на стёклах
   и с малостью/тусклостью пятна, поэтому тряска не дёргает луч;
2) выбросы за gate_sigma отбрасываются (ложное пятно, блик, грязь);
3) предсказание на измеренную задержку конвейера вперёд, к моменту
   исполнения серво, а не к моменту кадра.
Гироскоп IMU сюда не зашит: он компенсирует сдвиг кадра до детектора
(ego-motion), см. detector.shift_frame и docs/03.
"""


class BearingKalman:
    def __init__(self, process_noise=18.0, gate_sigma=4.0):
        self.q = float(process_noise)   # град^2/с^3
        self.gate = float(gate_sigma)
        self.x = None                   # [угол, скорость]
        self.p = None                   # ковариация 2x2
        self.t = None
        self.rejected = 0

    def reset(self):
        self.x = self.p = self.t = None
        self.rejected = 0

    @property
    def ready(self):
        return self.x is not None

    def _predict_to(self, t):
        dt = max(0.0, t - self.t)
        a, v = self.x
        a = a + v * dt
        p = self.p
        p00 = p[0][0] + 2 * dt * p[0][1] + dt * dt * p[1][1] + self.q * dt ** 3 / 3.0
        p01 = p[0][1] + dt * p[1][1] + self.q * dt ** 2 / 2.0
        p11 = p[1][1] + self.q * dt
        self.x = [a, v]
        self.p = [[p00, p01], [p01, p11]]
        self.t = t
        return dt

    def update(self, angle_deg, t, meas_sigma_deg=0.35):
        """Принять измерение. Возвращает True, если принято, False если выброс."""
        if self.x is None:
            self.x = [float(angle_deg), 0.0]
            self.p = [[4.0, 0.0], [0.0, 100.0]]
            self.t = t
            return True
        self._predict_to(t)
        r = max(0.02, float(meas_sigma_deg)) ** 2
        s = self.p[0][0] + r
        innov = float(angle_deg) - self.x[0]
        if abs(innov) > self.gate * (s ** 0.5):
            self.rejected += 1
            return False
        k0 = self.p[0][0] / s
        k1 = self.p[1][0] / s
        a, v = self.x
        p = self.p
        self.x = [a + k0 * innov, v + k1 * innov]
        self.p = [[(1 - k0) * p[0][0], (1 - k0) * p[0][1]],
                  [p[1][0] - k1 * p[0][0], p[1][1] - k1 * p[0][1]]]
        return True

    def coast(self, t):
        """Нет измерения: только предсказание (короткий HOLD)."""
        if self.x is not None:
            self._predict_to(t)

    def predict(self, t):
        """(угол, скорость) на момент t без изменения состояния."""
        if self.x is None:
            return None
        dt = max(0.0, t - self.t)
        return self.x[0] + self.x[1] * dt, self.x[1]

    @property
    def sigma_deg(self):
        if self.p is None:
            return float("inf")
        return max(0.0, self.p[0][0]) ** 0.5
