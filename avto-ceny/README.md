# Цены работ автоэлектрика

Опубликовано на GitHub по решению Геннадия 2026-12-17 (прежнее решение не публиковать отменено им же). Идея и исходный материал: Gennady Werenicz.

- `CENY-AVTOELEKTRIKA.md` / `.txt` — метод формирования цен, диагностика,
  запчасти, гарантия, прошивка и ключи отдельным разделом.
- `calculator_hour.py` — калькулятор себестоимости часа и сметы одной работы.
- `templates/raschot-chasa.csv` — вход калькулятора часа, свои цифры.
- `templates/smeta.md`, `templates/prajs.md` — шаблоны сметы и прайса.

Проверка калькулятора:
`python3 calculator_hour.py hour --input templates/raschot-chasa.csv`
