import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noutbuk.core import (all_methods, filter_methods, search_methods,
                          symptom_search, extract_checklist, Protocol, Journal)

class TestCore(unittest.TestCase):
    def test_methods_exist(self):
        ms = all_methods()
        self.assertGreaterEqual(len(ms), 18)
        for m in ms:
            text = m["path"].read_text(encoding="utf-8")
            self.assertIn("Когда применять", text, m["file"])
            self.assertIn("Чек-лист", text, m["file"])
            self.assertIn("Типовые неисправности", text, m["file"])
            self.assertIn("Подтверждение перед заменой", text, m["file"])
    def test_filter(self):
        self.assertTrue(filter_methods("obychn", "ne-vklyuchaetsya"))
        self.assertTrue(filter_methods("apple", "ne-zaryazhaetsya"))
    def test_search(self):
        self.assertTrue(search_methods("BIOS"))
        self.assertTrue(search_methods("подсветк"))
        self.assertTrue(search_methods("K53SD"))
        self.assertTrue(search_methods("A32-K53"))
        for q in ("EliteBook", "ThinkPad", "ZenBook", "Toughbook",
                  "CF-54", "Predator", "Katana"):
            self.assertTrue(search_methods(q), q)
    def test_brand_methods(self):
        files = {m["file"] for m in all_methods()}
        for f in ("hp-podrobno.md", "lenovo-podrobno.md",
                  "asus-podrobno.md", "panasonic-podrobno.md",
                  "acer-podrobno.md", "msi-podrobno.md"):
            self.assertIn(f, files)
        self.assertTrue(filter_methods("zashish", "obshaya"))
    def test_komponenty(self):
        files = {m["file"] for m in all_methods()}
        self.assertIn("komponenty-proverka.md", files)
        for q in ("мосфет", "Шоттки", "ESR", "ШИМ-контроллер",
                  "дроссель", "делитель"):
            self.assertTrue(search_methods(q), q)
        self.assertTrue(filter_methods("obychn", "ne-vklyuchaetsya"))
    def test_generaciya_usb(self):
        files = {m["file"] for m in all_methods()}
        self.assertIn("generaciya-drossel.md", files)
        self.assertIn("usb-podrobno.md", files)
        for q in ("генерация", "SW", "скважность", "пульсации",
                  "USB-C", "VBUS", "SuperSpeed", "PD-контроллер"):
            self.assertTrue(search_methods(q), q)
        self.assertTrue(filter_methods("obychn", "wifi-porty"))
    def test_k53sd_power_sequence(self):
        files = {m["file"] for m in all_methods()}
        self.assertIn("asus-k53sd-power-sequence.md", files)
        for q in ("K53SD", "power sequence", "RSMRST", "PWRBTN",
                  "SLP_S3", "PLTRST", "boardview"):
            self.assertTrue(search_methods(q), q)
    def test_symptom(self):
        hits = symptom_search("не включается нет изображения вентилятор")
        self.assertTrue(hits)
    def test_checklist(self):
        m = all_methods()[0]
        self.assertGreaterEqual(len(extract_checklist(m["path"])), 3)
    def test_journal(self):
        with tempfile.TemporaryDirectory() as d:
            j = Journal(d)
            p = Protocol("ThinkPad T480", "не включается", "Тест")
            p.add("Шаг", "19 В есть")
            j.save(p, "предохранитель", "F1", "5")
            self.assertEqual(len(j.records("ThinkPad")), 1)

if __name__ == "__main__":
    unittest.main()
