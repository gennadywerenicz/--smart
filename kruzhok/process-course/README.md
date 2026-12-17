# Курс «Что вокруг кода»

Полный курс, модули 1–10: экономика и ТЗ, Git и откат, логи и тесты/HIL,
KiCad ERC/DRC/BOM, ИИ безопасность, SearXNG приватность, люди и процесс,
CI/CD, безопасность человека, сдача проекта. На GitHub не опубликован.

Файлы:
- `KURS-VOKRUG-KODA.md` / `.txt` — курс целиком, с разделом исправлений.
- `templates/` — ТЗ на одном листе, `budget.py`, `.gitignore`, README
  проекта, `ROLES.md`, `DEMO.md`, `soglasie-roditelej.md` (шаблон,
  проверить локально).
- `examples/` — логер и график, pytest с маркером `hardware` и моком,
  `hil_safe.py`, `check_bom.py`, `build_pcb.py` (нужен KiCad >= 7),
  `clean_secrets.py`, `check_ai_answer.py`, `searx_filter.py`,
  `demo_check.py`, `check_docs.py`, `log_action.py`,
  `check_delivery.py`, `check_before_push.sh`, `make_archive.sh`,
  шаблон CI `.github/workflows/build.yml`, `test_logic.py`.
- `requirements.txt` — зависимости примеров, ставить в venv.

Безопасность: практика только на стенде низкого напряжения с ограничением
тока и человеком рядом. HIL без присмотра запрещён, `hil_safe.py` требует
флаг `--i-am-present`. Тесты мотор не запускают. CD устройство не прошивает.

Проверка без железа:
```sh
python3 -m py_compile templates/budget.py examples/*.py
bash -n examples/*.sh
cd examples && python3 -m pytest -m "not hardware" -v   # нужен pytest в venv
python3 templates/budget.py
python3 examples/build_pcb.py --dry-run
```
