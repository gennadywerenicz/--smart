# Примеры подробного PID/ТАУ

← [PID и ТАУ подробно](../README.md)

Здесь код раздела 10: чистая логика без HAL и глобальных состояний,
собирается и тестируется на обычном компьютере. Что внутри
`pid_tau_logic.h/.c`, по разделам:

- формы PID parallel/ISA/series и пересчёты с проверкой условий;
- дискретный PID: anti-windup back-calculation/conditional/clamp,
  derivative on measurement с Tustin-фильтром, setpoint weighting b/c,
  мёртвая зона ошибки, bias/feedforward аддитивно, bumpless;
- рампа задания вверх/вниз;
- FOPDT-модель с чистой задержкой кольцевым буфером, ZOH;
- идентификация FOPDT по step-логу с флагом неопределённости;
- Smith predictor с контролем расхождения модели;
- feedforward статический и lead-lag, gain scheduling интерполяцией;
- каскад с границами задания внутреннего контура, split-range;
- медиана 3/5, скалярный Kalman;
- autotune правила Ziegler-Nichols/Tyreus-Luyben и SIMC PI по модели;
- запасы устойчивости ISA PID + FOPDT, метрики лога IAE/ISE/перелёт/
  установление/насыщение/пересечения нуля.

Проверка:

```sh
gcc -std=c11 -Wall -Wextra -Werror pid_tau_logic.c test_pid_tau_logic.c -lm -o /tmp/test_pid_tau
/tmp/test_pid_tau
```

Ожидаемый вывод: `pid_tau_logic tests OK`.

Безопасный релейный опыт autotune с лимитами/отменой и проектная логика
термоконтроллера остаются в примерах ТЗ-10 и ТЗ-4, здесь не дублируются.
Здесь только правила пересчёта коэффициентов — сам опыт с колебаниями
живого объекта без лимитов и отмены не запускают. Аппаратной проверки
примеров не было; числовые параметры тестов учебные.

Симулятор и разбор лога: `pid_sim.py` — FOPDT с ambient offset,
задержкой, шумом/выбросами и фильтрами измерения; варианты PID
(P, PI SIMC, PID TL/ZN, anti-windup против none, feedforward);
релейный autotune на модели с проверочным пуском; CSV-лог и анализатор
метрик/симптомов. Только стандартная библиотека Python 3.

```sh
python3 pid_sim.py --scenario compare
python3 pid_sim.py --scenario autotune
python3 pid_sim.py --analyze sample_log.csv
python3 -m unittest -v test_pid_sim.py
```

Пример: `sample_log.csv` (настройка без anti-windup) и
`sample_log_analysis.txt` с выводом разбора. Раздел:
[07. Симулятор и разбор лога](../07-simulyator-i-razbor-loga.md).
