#!/usr/bin/env python3
"""Симулятор FOPDT + PID и разбор CSV-лога. Только стандартная библиотека.

Учебная модель, не измеренный объект:
PV_ss = ambient + K*u, u в промилле, PV в градусах Цельсия.
Задержка L — очередь прошлых u, динамика — точный ZOH-шаг первого порядка.
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Plant:
    ambient: float = 20.0
    gain: float = 0.08       # degC / permille
    tau: float = 60.0        # s
    delay: float = 5.0       # s, чистая задержка L
    pv: float = 20.0
    _queue: deque = field(default_factory=deque)

    def reset(self, pv: float | None = None) -> None:
        self.pv = self.ambient if pv is None else pv
        self._queue.clear()

    def step(self, u: float, dt: float, ambient: float | None = None) -> float:
        amb = self.ambient if ambient is None else ambient
        self._queue.append(u)
        # Число шагов задержки округляется к сетке dt; это честно видно в логе.
        steps = int(round(self.delay / dt))
        u_delayed = self._queue.popleft() if len(self._queue) > steps else 0.0
        alpha = 1.0 - math.exp(-dt / self.tau)
        self.pv += alpha * ((amb + self.gain * u_delayed) - self.pv)
        return self.pv


@dataclass
class Pid:
    kp: float
    ti: float | None = None       # s; None = нет I
    td: float = 0.0               # s
    b: float = 1.0                # вес задания в P
    d_on_measurement: bool = True
    d_filter_n: float = 8.0       # Tf = Td/N
    anti_windup: str = "backcalc" # backcalc | conditional | none
    u_min: float = 0.0
    u_max: float = 1000.0
    integral: float = 0.0         # уже в единицах выхода, промилле
    d_term: float = 0.0
    prev_pv: float | None = None
    prev_e: float | None = None

    def reset(self) -> None:
        self.integral = 0.0
        self.d_term = 0.0
        self.prev_pv = None
        self.prev_e = None

    def step(self, sp: float, pv: float, dt: float, feedforward: float = 0.0) -> tuple[float, bool]:
        e = sp - pv
        p = self.kp * (self.b * sp - pv)
        if self.td > 0 and self.prev_pv is not None:
            if self.d_on_measurement:
                d_raw = -self.kp * self.td * (pv - self.prev_pv) / dt
            else:
                d_raw = self.kp * self.td * (e - (self.prev_e or e)) / dt
            tf = self.td / self.d_filter_n
            alpha = dt / (dt + tf)
            self.d_term += alpha * (d_raw - self.d_term)
        else:
            self.d_term = 0.0

        i_candidate = self.integral
        if self.ti:
            i_candidate += (self.kp / self.ti) * e * dt
        u_unsat = feedforward + p + i_candidate + self.d_term
        u = min(self.u_max, max(self.u_min, u_unsat))
        saturated = u != u_unsat

        if self.ti:
            if self.anti_windup == "conditional" and saturated and e * (u_unsat - u) > 0:
                pass  # не копим интеграл дальше в насыщение
            elif self.anti_windup == "backcalc":
                self.integral = i_candidate
                tt = math.sqrt(self.ti * self.td) if self.td > 0 else self.ti
                self.integral += dt / tt * (u - u_unsat)
            else:  # none: учебный плохой вариант
                self.integral = i_candidate
        self.prev_pv = pv
        self.prev_e = e
        return u, saturated


@dataclass
class Measure:
    noise_sigma: float = 0.0
    outlier_prob: float = 0.0
    outlier_size: float = 2.0
    filter_kind: str = "none"     # none | median3 | ema
    ema_alpha: float = 0.25
    seed: int = 1
    _rng: random.Random = field(init=False)
    _hist: deque = field(default_factory=lambda: deque(maxlen=3))
    _ema: float | None = None

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def step(self, pv_true: float) -> tuple[float, float]:
        raw = pv_true + self._rng.gauss(0.0, self.noise_sigma)
        if self._rng.random() < self.outlier_prob:
            raw += self._rng.choice((-1.0, 1.0)) * self.outlier_size
        self._hist.append(raw)
        if self.filter_kind == "median3" and len(self._hist) == 3:
            return raw, statistics.median(self._hist)
        if self.filter_kind == "ema":
            self._ema = raw if self._ema is None else self._ema + self.ema_alpha * (raw - self._ema)
            return raw, self._ema
        return raw, raw


def metrics(rows: list[dict], band: float = 0.5) -> dict:
    """Метрики по строкам t_s/sp_c/pv_c/u_permille/saturated."""
    if len(rows) < 2:
        raise ValueError("лог слишком короткий")
    iae = ise = sat_time = 0.0
    crossings = 0
    sign_state = 0  # пересечения считаем с гистерезисом 0,2 C, иначе шум даёт сотни
    prev_e = rows[0]["sp_c"] - rows[0]["pv_c"]
    last_outside = None
    for i, r in enumerate(rows):
        e = r["sp_c"] - r["pv_c"]
        if abs(e) > band:
            last_outside = r["t_s"]
        if i:
            dt = r["t_s"] - rows[i - 1]["t_s"]
            if dt <= 0:
                raise ValueError("время в логе не возрастает")
            iae += abs(e) * dt
            ise += e * e * dt
            if r.get("saturated"):
                sat_time += dt
            sign = 1 if e > 0.2 else (-1 if e < -0.2 else 0)
            if sign and sign_state and sign != sign_state:
                crossings += 1
            if sign:
                sign_state = sign
        prev_e = e
    sp_final = rows[-1]["sp_c"]
    direction = 1.0 if sp_final >= rows[0]["pv_c"] else -1.0
    overshoot = max(0.0, max(direction * (r["pv_c"] - sp_final) for r in rows))
    tail = rows[-max(2, len(rows) // 10):]
    steady_error = statistics.fmean(r["sp_c"] - r["pv_c"] for r in tail)
    du = [abs(rows[i]["u_permille"] - rows[i - 1]["u_permille"]) for i in range(1, len(rows))]
    duration = rows[-1]["t_s"] - rows[0]["t_s"]
    return {
        "overshoot_c": overshoot,
        "settling_s": (None if last_outside is None or last_outside >= rows[-1]["t_s"]
                       else last_outside - rows[0]["t_s"]),
        "iae_c_s": iae,
        "ise_c2_s": ise,
        "saturation_pct": 100.0 * sat_time / duration if duration else 0.0,
        "zero_crossings": crossings,
        "steady_error_c": steady_error,
        "u_step_median": statistics.median(du) if du else 0.0,
        "u_step_p95": sorted(du)[int(0.95 * (len(du) - 1))] if du else 0.0,
    }


def simulate(pid: Pid, *, sp: float = 55.0, duration: float = 600.0, dt: float = 0.5,
             plant: Plant | None = None, measure: Measure | None = None,
             feedforward: bool = False, sp_ramp_per_s: float | None = None,
             ambient_step: tuple[float, float] | None = None) -> list[dict]:
    plant = plant or Plant()
    measure = measure or Measure()
    plant.reset()
    pid.reset()
    rows = []
    sp_now = plant.pv
    steps = int(duration / dt) + 1
    for i in range(steps):
        t = i * dt
        if sp_ramp_per_s:
            sp_now += max(-sp_ramp_per_s * dt, min(sp_ramp_per_s * dt, sp - sp_now))
        else:
            sp_now = sp
        raw, pv_meas = measure.step(plant.pv)
        ff = (sp_now - plant.ambient) / plant.gain if feedforward else 0.0
        u, sat = pid.step(sp_now, pv_meas, dt, ff)
        rows.append({"t_s": t, "sp_c": sp_now, "pv_c": plant.pv, "pv_raw_c": raw,
                     "pv_meas_c": pv_meas, "u_permille": u, "saturated": int(sat),
                     "mode": "pid", "fault": 0})
        amb = ambient_step[1] if ambient_step and t >= ambient_step[0] else plant.ambient
        plant.step(u, dt, amb)
    return rows


def relay_autotune(*, sp: float = 45.0, bias: float = 450.0, relay_d: float = 200.0,
                   hysteresis: float = 0.2, dt: float = 0.5, max_time: float = 900.0,
                   max_pv: float = 60.0, plant: Plant | None = None,
                   measure: Measure | None = None) -> dict:
    """Релейный опыт на модели с лимитами; на железе нужны те же стоп-условия."""
    plant = plant or Plant()
    measure = measure or Measure(noise_sigma=0.03, filter_kind="median3", seed=7)
    plant.reset()
    u = bias + relay_d
    rows, switch_times, peaks, troughs = [], [], [], []
    cycle_max, cycle_min = -1e9, 1e9
    prev_u = u
    for i in range(int(max_time / dt) + 1):
        t = i * dt
        raw, pv_meas = measure.step(plant.pv)
        if pv_meas > sp + hysteresis:
            u = bias - relay_d
        elif pv_meas < sp - hysteresis:
            u = bias + relay_d
        if u != prev_u:
            if u > prev_u:  # начало нагрева: предыдущий минимум завершён
                if cycle_min < 1e8:
                    troughs.append(cycle_min)
                switch_times.append(t)
                cycle_min = plant.pv
            else:
                if cycle_max > -1e8:
                    peaks.append(cycle_max)
                cycle_max = plant.pv
            prev_u = u
        cycle_max = max(cycle_max, plant.pv)
        cycle_min = min(cycle_min, plant.pv)
        rows.append({"t_s": t, "sp_c": sp, "pv_c": plant.pv, "pv_raw_c": raw,
                     "pv_meas_c": pv_meas, "u_permille": u, "saturated": 0,
                     "mode": "autotune", "fault": 0})
        if plant.pv > max_pv:
            raise RuntimeError("autotune остановлен по max_pv")
        if len(switch_times) >= 5 and len(peaks) >= 3 and len(troughs) >= 3:
            break
        plant.step(u, dt)
    if len(switch_times) < 4:
        raise RuntimeError("autotune не дал устойчивых колебаний за max_time")
    periods = [b - a for a, b in zip(switch_times, switch_times[1:])]
    tu = statistics.fmean(periods[-3:])
    amplitude = (statistics.fmean(peaks[-3:]) - statistics.fmean(troughs[-3:])) / 2.0
    if amplitude <= hysteresis:
        raise RuntimeError("амплитуда autotune сравнима с гистерезисом/шумом")
    ku = 4.0 * relay_d / (math.pi * amplitude)
    gains = {
        "zn": {"kp": 0.6 * ku, "ti": 0.5 * tu, "td": 0.125 * tu},
        "tl": {"kp": ku / 3.2, "ti": 2.2 * tu, "td": tu / 6.3},
    }
    return {"tu_s": tu, "amplitude_c": amplitude, "ku": ku, "gains": gains, "rows": rows}


def write_csv(rows: list[dict], path: str) -> None:
    fields = ["t_s", "sp_c", "pv_c", "pv_raw_c", "pv_meas_c",
              "u_permille", "saturated", "mode", "fault"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.4f}" if isinstance(r.get(k), float) else r.get(k, ""))
                        for k in fields})


def read_csv(path: str) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "t_s": float(r["t_s"]), "sp_c": float(r["sp_c"]),
                "pv_c": float(r["pv_c"]), "u_permille": float(r["u_permille"]),
                "saturated": int(float(r.get("saturated") or 0)),
            })
    if len(rows) < 2:
        raise ValueError("в CSV меньше двух строк")
    return rows


def diagnose(rows: list[dict], m: dict | None = None) -> list[str]:
    m = m or metrics(rows)
    hints = []
    if m["saturation_pct"] > 10 and m["overshoot_c"] > 1.0:
        hints.append("долгое насыщение + перелёт: проверить anti-windup, рампу SP и feedforward")
    if m["overshoot_c"] > 2.0:
        hints.append("большой перелёт: снизить Kp, увеличить Ti, проверить anti-windup и рампу SP")
    if m["zero_crossings"] >= 6:
        hints.append("много пересечений нуля: мало запаса по фазе, снизить Kp/полосу или проверить задержку L")
    if m["u_step_p95"] > 80:
        hints.append("выход дёргается: шум PV, Kd/D-фильтр, выбросы датчика; сравнить PI и медиану/EMA")
    if abs(m["steady_error_c"]) > 0.5 and m["saturation_pct"] < 5 and m["zero_crossings"] < 6:
        hints.append("постоянная ошибка без насыщения: нет/мал I, мёртвая зона или неверный feedforward/bias")
    if m["settling_s"] is None:
        hints.append("в полосу допуска не вошёл: смотреть насыщение, знак, шкалу выхода и модель объекта")
    if not hints:
        hints.append("грубых симптомов нет; сравнить IAE/перелёт с другой настройкой на том же опыте")
    return hints


PRESETS = {
    "p_only": lambda: Pid(kp=60.0),
    "pi_simc": lambda: Pid(kp=50.0, ti=60.0),
    "pid_tl": lambda: Pid(kp=55.0, ti=95.0, td=7.0),
    "pid_zn": lambda: Pid(kp=95.0, ti=20.0, td=5.0),
    "pid_aw": lambda: Pid(kp=55.0, ti=30.0, td=7.0),
    "pid_no_aw": lambda: Pid(kp=55.0, ti=30.0, td=7.0, anti_windup="none"),
    "pid_ff": lambda: Pid(kp=55.0, ti=95.0, td=7.0),
}


def fmt_metrics(name: str, m: dict) -> str:
    settle = "нет" if m["settling_s"] is None else f"{m['settling_s']:.0f}"
    return (f"{name:12s} перелёт {m['overshoot_c']:5.2f} C | установление {settle:>4s} c | "
            f"IAE {m['iae_c_s']:7.1f} | насыщ. {m['saturation_pct']:4.1f}% | "
            f"пересеч. {m['zero_crossings']:2d} | уст. ошибка {m['steady_error_c']:+.2f} C")


def main() -> None:
    ap = argparse.ArgumentParser(description="FOPDT+PID симулятор и разбор CSV")
    ap.add_argument("--scenario", choices=("compare", "autotune", "step"), default="compare")
    ap.add_argument("--preset", choices=tuple(PRESETS), default="pid_zn")
    ap.add_argument("--csv", help="куда записать CSV-лог")
    ap.add_argument("--analyze", help="разобрать существующий CSV вместо симуляции")
    ap.add_argument("--noise", type=float, default=0.05)
    ap.add_argument("--outliers", type=float, default=0.002)
    args = ap.parse_args()

    if args.analyze:
        rows = read_csv(args.analyze)
        m = metrics(rows)
        print(fmt_metrics("лог", m))
        for h in diagnose(rows, m):
            print("-", h)
        return

    if args.scenario == "autotune":
        result = relay_autotune()
        print(f"Tu={result['tu_s']:.1f} c, a={result['amplitude_c']:.2f} C, Ku={result['ku']:.1f} промилле/C")
        for name, g in result["gains"].items():
            print(f"{name}: Kp={g['kp']:.1f}, Ti={g['ti']:.1f} c, Td={g['td']:.1f} c")
            rows = simulate(Pid(**g), measure=Measure(noise_sigma=args.noise, seed=3))
            print(" ", fmt_metrics(name + " проверка", metrics(rows)))
        if args.csv:
            write_csv(result["rows"], args.csv)
        return

    if args.scenario == "step":
        rows = simulate(PRESETS[args.preset](),
                        measure=Measure(noise_sigma=args.noise, outlier_prob=args.outliers, seed=3))
        m = metrics(rows)
        print(fmt_metrics(args.preset, m))
        for h in diagnose(rows, m):
            print("-", h)
        if args.csv:
            write_csv(rows, args.csv)
        return

    print("Объект: ambient=20 C, K=0.08 C/промилле, tau=60 c, L=5 c; SP 20->55 C, шум sigma=0.05 C")
    for name, make in PRESETS.items():
        rows = simulate(make(), measure=Measure(noise_sigma=args.noise,
                                                outlier_prob=args.outliers, seed=3),
                        feedforward=(name == "pid_ff"))
        print(fmt_metrics(name, metrics(rows)))
        if args.csv and name == args.preset:
            write_csv(rows, args.csv)


if __name__ == "__main__":
    main()
