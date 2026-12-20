# -*- coding: utf-8 -*-
"""Тесты mk-navigator: каталог, поиск, мастер, калькуляторы, база, импорт.
Запуск: python3 -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mknav import core, db


class TestCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.methods = core.list_methods()

    def test_methods_exist(self):
        self.assertGreaterEqual(len(self.methods), 40)

    def test_all_sections_covered(self):
        have = {m.section for m in self.methods}
        for s in core.SECTIONS:
            self.assertIn(s, have, f"нет методик раздела {s}")

    def test_every_method_has_checklist_and_sections(self):
        for m in self.methods:
            self.assertGreaterEqual(len(m.checklist()), 5, m.id)
            titles = [t for t, _ in m.sections_text()]
            for need in ("Короткий ответ", "Практика", "Границы", "Итог"):
                self.assertTrue(any(need in t for t in titles),
                                f"{m.id}: нет раздела {need}")

    def test_no_arduino(self):
        for m in self.methods:
            low = m.text().lower()
            # Arduino допустим только в отрицании
            for line in low.splitlines():
                if "arduino" in line:
                    self.assertTrue(
                        any(w in line for w in
                            ("без", "не ", "нет", "запрещ", "вместо")),
                        f"{m.id}: {line}")

    def test_search_finds_pid(self):
        hits = core.search_methods(self.methods, "пид раскачивается")
        self.assertTrue(hits)
        self.assertIn("pid", hits[0][1].id)

    def test_search_empty(self):
        self.assertEqual(core.search_methods(self.methods, "а б"), [])


class TestWizard(unittest.TestCase):
    def test_wifi_plus_hard_is_hybrid(self):
        r = core.decide_architecture(
            {"radio": "wifi", "determinism": "hard"})
        self.assertIn("Связка", r["platform"])

    def test_wifi_soft_is_esp32(self):
        r = core.decide_architecture(
            {"radio": "wifi", "determinism": "soft",
             "complexity": "complex"})
        self.assertIn("ESP32", r["platform"])
        self.assertIn("FreeRTOS", r["structure"])

    def test_hard_no_radio_is_stm32(self):
        r = core.decide_architecture(
            {"radio": "none", "determinism": "hard",
             "complexity": "simple"})
        self.assertIn("STM32", r["platform"])
        self.assertIn("автомат", r["structure"])

    def test_battery_years_need_info(self):
        r = core.decide_architecture(
            {"radio": "ble", "power": "battery_years"})
        self.assertTrue(any("need_info" in n for n in r["need_info"]))

    def test_can_need_manual(self):
        r = core.decide_architecture({"interfaces": "can"})
        self.assertTrue(any("need_manual" in n for n in r["need_manual"]))
        self.assertIn("can", r["next_methods"])

    def test_danger_adds_failsafe(self):
        r = core.decide_architecture({"safety": "danger"})
        self.assertIn("watchdog-brownout-failsafe", r["next_methods"])

    def test_next_methods_exist_in_catalog(self):
        ids = {m.id for m in core.list_methods()}
        for answers in ({"radio": "wifi", "determinism": "hard"},
                        {"radio": "none", "complexity": "complex",
                         "safety": "danger", "interfaces": "can",
                         "power": "auto", "update": "ota"},
                        {"radio": "ble", "power": "battery_years",
                         "interfaces": "rs485"}):
            r = core.decide_architecture(answers)
            for mid in r["next_methods"]:
                self.assertIn(mid, ids, f"мастер ведёт в никуда: {mid}")


class TestCalculators(unittest.TestCase):
    def test_divider(self):
        v, ma = core.voltage_divider(24, 47000, 10000)
        self.assertAlmostEqual(v, 4.21, places=2)
        self.assertAlmostEqual(ma, 0.421, places=3)

    def test_divider_inverse(self):
        r1 = core.divider_for_target(24, 3.3, 10000)
        v, _ = core.voltage_divider(24, r1, 10000)
        self.assertAlmostEqual(v, 3.3, places=6)

    def test_baud_error_small(self):
        actual, err = core.baud_error(170_000_000, 115200)
        self.assertLess(abs(err), 0.1)

    def test_ring_buffer_power_of_two(self):
        size = core.ring_buffer_size(11520, 50)
        self.assertEqual(size & (size - 1), 0)
        self.assertGreaterEqual(size, 11520 * 0.05 * 2)

    def test_battery(self):
        avg = core.avg_current(5, 40, 200, 300)
        days = core.battery_life_days(2400, avg)
        self.assertGreater(days, 365)

    def test_pid_zn(self):
        r = core.pid_ziegler_nichols(8, 12)
        kp, ti, td = r["PID"]
        self.assertAlmostEqual(kp, 4.8)
        self.assertAlmostEqual(ti, 6.0)
        self.assertAlmostEqual(td, 1.5)

    def test_ntc(self):
        self.assertAlmostEqual(core.ntc_resistance(10000, 3.3, 1.65),
                               10000, places=3)
        with self.assertRaises(ValueError):
            core.ntc_resistance(10000, 3.3, 3.3)

    def test_stack(self):
        self.assertGreater(core.stack_estimate(256, 6), 256 * 6)


class TestProtocol(unittest.TestCase):
    def test_render_and_journal(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "journal.jsonl")
            p = core.Protocol("чек-лист", "Тест")
            p.add("Шаг один", "норма", "3,3 В")
            p.add("Шаг два", "отклонение", "пульсации")
            p.add("Шаг три", "пропущено", "")
            text = p.render()
            self.assertIn("отклонений: 1", text)
            self.assertIn("need_info", text)
            p.save(path)
            recs = core.read_journal(path)
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["title"], "Тест")


class TestDb(unittest.TestCase):
    def test_chunking(self):
        text = "# Заголовок\n\n" + ("абзац про таймер. " * 50 + "\n\n") * 10
        chunks = db.chunk_text(text, max_chars=500)
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(c) <= 600 for _, c in chunks))

    def test_import_search_dedupe_replace(self):
        with tempfile.TemporaryDirectory() as d:
            dbpath = os.path.join(d, "t.db")
            doc = os.path.join(d, "manual.md")
            with open(doc, "w", encoding="utf-8") as f:
                f.write("# FDCAN\n\nSample point и битрейт считаются "
                        "по prescaler и сегментам BS1 BS2.\n")
            conn = db.connect(dbpath)
            r1 = db.import_file(conn, doc, kind="manual",
                                meta={"doc_id": "RM0440", "revision": "9"})
            self.assertEqual(r1["status"], "imported")
            r2 = db.import_file(conn, doc, kind="manual")
            self.assertEqual(r2["status"], "skipped-duplicate")
            hits = db.search(conn, "sample point битрейт")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["kind"], "manual")
            # новая ревизия того же файла
            with open(doc, "w", encoding="utf-8") as f:
                f.write("# FDCAN rev10\n\nBus-off восстановление после "
                        "128 вхождений.\n")
            r3 = db.import_file(conn, doc, kind="manual", replace=True)
            self.assertEqual(r3["status"], "replaced")
            self.assertTrue(db.search(conn, "bus-off"))
            self.assertFalse(db.search(conn, "prescaler"))
            conn.close()

    def test_import_from_mk_coder_dedupes_and_keeps_pages(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            src_path = os.path.join(d, "mk.db")
            src = sqlite3.connect(src_path)
            src.executescript(
                "CREATE TABLE sources(id INTEGER PRIMARY KEY,path TEXT,"
                "title TEXT,kind TEXT,vendor TEXT,doc_id TEXT,"
                "revision TEXT,language TEXT,sha256 TEXT,"
                "page_count INTEGER,imported_at TEXT);"
                "CREATE TABLE chunks(id INTEGER PRIMARY KEY,"
                "source_id INTEGER,heading TEXT,keywords TEXT,body TEXT,"
                "page_from INTEGER,page_to INTEGER);")
            src.executemany(
                "INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                    (1, "../../user/files/RM0440.pdf", "RM0440 manual",
                     "manual", "ST", "RM0440", "9", "en", "sha-rm",
                     100, "2026-12-18 00:00:00"),
                    (2, "../PRAVILA-G474.md", "PRAVILA-G474.md",
                     "local", "", "", "", "", "", 0, ""),
                    (3, "../stm32g474-textbook/README.md", "README.md",
                     "local", "", "", "", "", "", 0, ""),
                    (4, "knowledge/DMA.md", "DMA.md",
                     "local", "", "", "", "", "", 0, "")])
            src.executemany(
                "INSERT INTO chunks VALUES (?,?,?,?,?,?,?)", [
                    (1, 1, "FDCAN", "fdcan", "Bus-off recovery text.",
                     42, 43),
                    (2, 2, "Правила", "правила", "Проверяй errata.",
                     None, None),
                    (3, 3, "Учебник", "", "Не дублировать.", None, None),
                    (4, 4, "DMA", "", "Не дублировать.", None, None)])
            src.commit()
            src.close()
            conn = db.connect(os.path.join(d, "nav.db"))
            r1 = db.import_from_mk_coder(conn, src_path)
            self.assertEqual((r1["added_sources"], r1["added_chunks"]),
                             (2, 2))
            self.assertEqual(r1["excluded_sources"], 2)
            hits = db.search(conn, "bus-off recovery")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["kind"], "manual")
            self.assertEqual(hits[0]["page"], 42)
            self.assertIn("RM0440 rev 9", hits[0]["heading"])
            r2 = db.import_from_mk_coder(conn, src_path)
            self.assertEqual(r2["added_sources"], 0)
            self.assertEqual(r2["skipped_sources"], 2)
            self.assertEqual(db.stats(conn)["sources"], 2)
            conn.close()

    def test_search_empty_is_honest(self):
        with tempfile.TemporaryDirectory() as d:
            conn = db.connect(os.path.join(d, "t.db"))
            self.assertEqual(db.search(conn, "квантовый флюкс"), [])
            conn.close()


if __name__ == "__main__":
    unittest.main()
