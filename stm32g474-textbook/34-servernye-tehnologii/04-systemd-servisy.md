# 04. systemd: свой сервис, который переживает перезагрузку

## Unit копипастом

Приложение из `examples/app.py` как сервис. Полный файл —
`examples/myapp.service`, суть:

```ini
[Unit]
Description=MyApp telemetry service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=myapp
WorkingDirectory=/opt/myapp
ExecStart=/usr/bin/python3 /opt/myapp/app.py --port 8000
Restart=on-failure
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

Установка:

```sh
sudo useradd --system --home /opt/myapp --shell /usr/sbin/nologin myapp
sudo mkdir -p /opt/myapp && sudo cp examples/app.py /opt/myapp/
sudo cp examples/myapp.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now myapp     # автозапуск + старт сейчас
systemctl status myapp
journalctl -u myapp -f                 # живой лог
```

`enable` и `start` — разные вещи: enable ставит автозапуск при
загрузке, start запускает сейчас. `--now` делает оба. Сервис,
который «работал», но не был enable, после ребута не поднимется —
классика жанра.

## Что важно в unit

- `User=` — отдельный системный юзер без shell. Приложение от root
  при взломе отдаёт всю машину; от своего юзера — только свои файлы.
- `Restart=on-failure` + `RestartSec` — падение лечится само, но
  не долбит в цикле без паузы. `Restart=always` — ещё и при чистом
  выходе; для своих сервисов обычно on-failure честнее.
- `After=network-online.target` — стартовать, когда сеть реально
  поднялась, а не когда «интерфейс существует». Сервису, который
  слушает только localhost, хватит `network.target`.
- `Environment=` и `EnvironmentFile=` — настройки и секреты вне
  кода. Файл с секретами: владелец root, права 600.
- Лимиты: `MemoryMax=512M`, `CPUQuota=50%` — сервис не съест
  машину целиком при утечке. `LimitNOFILE=` — если много
  соединений, дефолт может кончиться раньше памяти.
- Песочница одной строкой каждая: `ProtectSystem=strict`,
  `PrivateTmp=true`, `NoNewPrivileges=true`,
  `ReadWritePaths=/opt/myapp/data`. Включать по одной и проверять
  лог: песочница честно ломает то, что писало куда попало.
- `Type=simple` — процесс сам и есть сервис. `Type=notify` —
  приложение само говорит systemd «готов» (sd_notify);
  `Type=forking` — старые демоны, сами уходят в фон. Своему коду
  simple, форкаться не надо.

Проверка unit до установки: `systemd-analyze verify myapp.service`
ловит опечатки в путях и директивах. После правки unit —
`daemon-reload`, иначе systemd работает по старой копии и ты
отлаживаешь не тот файл.

## Управление и диагностика

```sh
systemctl status myapp            # состояние, последние строки лога
systemctl restart myapp
systemctl is-enabled myapp        # автозапуск включён?
journalctl -u myapp --since today # лог за сегодня
journalctl -u myapp -p err        # только ошибки
systemctl list-units --failed     # что вообще упало в системе
systemd-analyze blame             # кто тормозит загрузку
```

Состояния, которые надо различать: `active (running)` — жив;
`activating` — стартует или в цикле рестартов; `failed` — умер и
сдался; `inactive (dead)` — остановлен чисто. Цикл рестартов
виден по счётчику в status и повторным строкам в journal.

## Таймеры вместо cron

Периодическая задача — пара `.service` + `.timer`:

```ini
# /etc/systemd/system/myapp-backup.timer
[Unit]
Description=Nightly myapp backup
[Timer]
OnCalendar=*-*-* 03:30:00
Persistent=true
[Install]
WantedBy=timers.target
```

`Persistent=true` — пропустили время (машина спала/была выключена),
запустить при включении. Лог задачи — тот же journalctl по имени
сервиса, а не потерянное письмо cron. Проверка:
`systemctl list-timers`, ручной запуск `systemctl start myapp-backup.service`.

Зависимости между своими сервисами: `After=` — порядок,
`Requires=`/`Wants=` — кого подтянуть. Порядок без Requires не
запускает соседа, Requires без After не гарантирует порядок —
нужны оба, когда нужны оба.
