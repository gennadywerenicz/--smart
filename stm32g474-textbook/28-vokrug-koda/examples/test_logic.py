"""Хост-тесты логики без железа: бюджет, парсер лога, анализ, архив.

Гоняются локально и в CI: python3 -m pytest test_logic.py -q
Без pytest тоже: python3 test_logic.py (тот же набор, простой раннер).
"""
import tempfile
from pathlib import Path

from analyze_log import analyze
from budget import calc
from check_delivery import check_delivery, sha256
from logger import parse_line


def test_budget_example():
    # Контрольный пример: BOM 176, доставка 30, запас 20% от 206 = 41.2
    r = calc()
    assert abs(r["bom_one"] - 176.0) < 0.01, r
    assert abs(r["cash"] - 247.2) < 0.01, r
    assert r["hours"] == 42.0 and r["labor"] == 1050.0, r
    # Серия делит разработку: цена за штуку падает.
    assert calc(units=10)["per_unit"] < r["per_unit"]


def test_parse_line():
    assert parse_line("100,5200,25,48100,RUN,OK")[1] == "5200"
    assert parse_line("мусор") is None
    assert parse_line("1,2,3") is None


def test_analyze_sample():
    r = analyze(Path(__file__).with_name("log_sample.csv"),
                current_limit_ma=100000)
    assert r["rows"] == 5 and r["bad"] == 0, r
    assert r["current_max_ma"] == 150000, r
    assert len(r["faults"]) == 2 and r["over_limit"] == 1, r


def test_delivery_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "v1.0"
        (root / "gerber").mkdir(parents=True)
        (root / "release").mkdir()
        (root / "README.md").write_text("readme", encoding="utf-8")
        (root / "bom.csv").write_text("Designator\nU1\n", encoding="utf-8")
        (root / "gerber" / "top.gbr").write_text("gerber", encoding="utf-8")
        (root / "release" / "fw.bin").write_bytes(b"\x00\x01")
        (root / "board.kicad_sch").write_text("sch", encoding="utf-8")
        lines = [f"{sha256(f)}  {f.relative_to(root)}"
                 for f in sorted(root.rglob("*")) if f.is_file()]
        (root / "SHA256SUMS").write_text("\n".join(lines) + "\n",
                                         encoding="utf-8")
        errors, _ = check_delivery(root)
        assert errors == [], errors
        (root / "release" / "fw.bin").write_bytes(b"\x02")  # порча файла
        errors, _ = check_delivery(root)
        assert any("fw.bin" in e for e in errors), errors


if __name__ == "__main__":
    test_budget_example()
    test_parse_line()
    test_analyze_sample()
    test_delivery_roundtrip()
    print("test_logic OK (4 теста, без платы и pytest)")
