import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from selhoz.core import (all_species, cost_breakdown, egg_cost,
                         find_species, journal_add, journal_read,
                         load_catalog, meat_cost, milk_cost, search)

ANIMAL_SECTIONS = {
    "Кратко", "Особенности и породы", "Продукция и сроки",
    "Содержание и условия", "Кормление по возрастам",
    "Размножение и сроки", "Болезни и лечение",
    "Сильные и слабые стороны", "Что нельзя и что вредно",
    "Простая диагностика без лаборатории",
    "Частые ошибки", "Границы и проверка",
}
PLANT_SECTIONS = {
    "Кратко", "Особенности и сорта", "Урожай и сроки",
    "Почва, pH и место", "Питание и удобрения",
    "Посев, посадка и уход по сезонам", "Болезни, вредители и защита",
    "Сильные и слабые стороны", "Что нельзя и что вредно",
    "Простая диагностика без лаборатории",
    "Частые ошибки", "Границы и проверка",
}


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.species = all_species(cls.catalog)

    def test_groups_present(self):
        self.assertIn("zhivotnye", self.catalog)
        self.assertIn("rasteniya", self.catalog)
        self.assertGreater(len(self.catalog["zhivotnye"]), 5)
        self.assertGreater(len(self.catalog["rasteniya"]), 4)

    def test_species_count(self):
        animals = [s for s in self.species if s.group == "zhivotnye"]
        plants = [s for s in self.species if s.group == "rasteniya"]
        self.assertGreaterEqual(len(animals), 25)
        self.assertGreaterEqual(len(plants), 50)

    def test_key_species_present(self):
        for slug in ("korovy", "svini", "kroliki", "nutrii", "kozy", "ovtsy",
                     "loshadi", "kury", "utki", "gusi", "indeyki", "perepela",
                     "karp", "pchely", "kartofel", "tomat", "ogurets",
                     "yablonya", "klubnika", "golubika", "pshenitsa"):
            self.assertIsNotNone(find_species(self.catalog, slug), slug)

    def test_sections_complete(self):
        for sp in self.species:
            titles = {t for t, _ in sp.sections}
            if sp.group == "derevnya":
                continue
            expected = ANIMAL_SECTIONS if sp.group == "zhivotnye" else PLANT_SECTIONS
            self.assertTrue(expected.issubset(titles),
                            f"{sp.slug}: не хватает {expected - titles}")

    def test_sections_not_empty(self):
        for sp in self.species:
            for title, body in sp.sections:
                self.assertGreater(len(body), 40,
                                   f"{sp.slug} / {title}: раздел слишком короткий")

    def test_keywords_present(self):
        for sp in self.species:
            self.assertTrue(sp.keywords, f"{sp.slug}: нет ключевых слов")

    def test_no_drug_dosages(self):
        # Дозировки лекарств не выдумываем: ищем подозрительные паттерны.
        import re
        pattern = re.compile(r"\d+\s*(мг/кг|мл/кг|г/кг|мг на кг)")
        for sp in self.species:
            if sp.group != "zhivotnye":
                continue  # соль в посоле и удобрения — не лекарства
            self.assertIsNone(pattern.search(sp.full_text()),
                              f"{sp.slug}: похожа на выдуманную дозировку")


class SafetyLanguageTest(unittest.TestCase):
    def test_safety_warnings_and_language_ui(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        for rel in ["README.md", "main.py", "docs/TELEGRAM-BOT.md",
                    "data/derevnya/ekstrenno/ekstrenno-pogolovye.md",
                    "data/derevnya/zashchita/preparaty-zashchity.md",
                    "data/derevnya/uboy/uboy-i-razdelka.md"]:
            body = (root / rel).read_text(encoding="utf-8")
            self.assertIn("не инструкция для повторения", body, rel)
        import main as main_mod
        self.assertEqual(set(main_mod.LANGUAGES), {"ru", "en", "pl", "es"})
        for code in main_mod.LANGUAGES:
            self.assertIn("warn", main_mod.UI[code])
            self.assertIn("note", main_mod.UI[code])

class ExpansionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.species = all_species(cls.catalog)

    def test_new_derevnya_sections_present(self):
        for slug in ("voda-i-vodopoy", "navoz-i-pomet",
                     "pastbishche-i-vypas", "vrediteli-i-zashchita",
                     "teplitsa-i-rassada", "sad-obrezka-privivka",
                     "uboy-i-razdelka", "zima-v-hozyaystve",
                     "dengi-hozyaystva", "dokumenty-i-prodazha",
                     "pivo-vino-agrousadba"):
            self.assertIsNotNone(find_species(self.catalog, slug), slug)
        derevnya = [s for s in self.species if s.group == "derevnya"]
        self.assertGreaterEqual(len(derevnya), 39)

    def test_zashchita_ekstrenno_present(self):
        for slug in ("bolezni-rasteniy", "preparaty-zashchity",
                     "sornyaki-i-defitsity", "ekstrenno-indeks",
                     "ekstrenno-urozhay", "ekstrenno-pogolovye"):
            sp = find_species(self.catalog, slug)
            self.assertIsNotNone(sp, slug)
            self.assertGreater(len(sp.full_text()), 6000, slug)
        text = find_species(self.catalog, "preparaty-zashchity").full_text().lower()
        for word in ("frac", "irac", "hrac", "срок ожидания", "этикетк"):
            self.assertIn(word, text)

    def test_bees_maximal(self):
        bees = find_species(self.catalog, "pchely")
        self.assertIsNotNone(bees)
        self.assertGreaterEqual(len(bees.sections), 20)
        text = bees.full_text().lower()
        for word in ("варроа", "омшаник", "роение", "канди", "гнилец",
                     "нозематоз", "медогонк", "вощин", "подсадка матки",
                     "зимова", "карника", "бакфаст"):
            self.assertIn(word, text)

    def test_horses_maximal(self):
        horses = find_species(self.catalog, "loshadi")
        self.assertIsNotNone(horses)
        self.assertGreaterEqual(len(horses.sections), 20)
        text = horses.full_text().lower()
        for word in ("хомут", "упряж", "дуга", "оглобл", "ковка",
                     "копыт", "колики", "жеребение", "мерин", "седло",
                     "уздечк", "белорусская упряжная", "запряжк"):
            self.assertIn(word, text)


    def test_key_plants_maximal(self):
        for slug in ("klubnika", "ogurets", "tomat", "perets"):
            sp = find_species(self.catalog, slug)
            self.assertIsNotNone(sp, slug)
            self.assertGreaterEqual(len(sp.sections), 16, slug)
            self.assertGreater(len(sp.full_text()), 9000, slug)

    def test_trees_present(self):
        for slug in ("persik", "ryabina", "kalina", "boyaryshnik",
                     "gretskiy-orekh", "funduk", "bereza", "dub",
                     "sosna", "el", "osina", "olkha", "lipa", "klen",
                     "iva"):
            self.assertIsNotNone(find_species(self.catalog, slug), slug)

    def test_all_plants_deep(self):
        plants = [s for s in self.species if s.group == "rasteniya"]
        for sp in plants:
            self.assertGreater(len(sp.full_text()), 4500,
                               f"{sp.slug}: растение раскрыто мелко")


class CalculatorTest(unittest.TestCase):
    def test_cost_breakdown(self):
        result = cost_breakdown(10, 2.0, 5.0, 25)
        self.assertAlmostEqual(result["feed_cost"], 20.0)
        self.assertAlmostEqual(result["total_cost"], 25.0)
        self.assertAlmostEqual(result["per_unit"], 1.0)
        self.assertAlmostEqual(result["feed_share_pct"], 80.0)

    def test_egg_milk_meat(self):
        # 120 г/день, 30 дней = 3,6 кг; цена 1; 20 яиц -> 0,18 за яйцо
        self.assertAlmostEqual(
            egg_cost(120, 30, 20, 1.0)["per_unit"], 0.18)
        self.assertAlmostEqual(
            milk_cost(10, 0.5, 20)["per_unit"], 0.25)
        self.assertAlmostEqual(
            meat_cost(3.5, 100, 1.0)["per_unit"], 3.5)

    def test_calculator_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            cost_breakdown(1, 1, 0, 0)
        with self.assertRaises(ValueError):
            cost_breakdown(-1, 1, 0, 1)


class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def test_search_by_name(self):
        results = search(self.catalog, "коровы")
        self.assertTrue(results)
        self.assertEqual(results[0][0].slug, "korovy")

    def test_search_symptom(self):
        results = search(self.catalog, "мастит")
        self.assertTrue(results)
        slugs = [sp.slug for sp, _sec, _score in results]
        self.assertIn("korovy", slugs)

    def test_search_incubation(self):
        results = search(self.catalog, "инкубация температура")
        self.assertTrue(results)
        cats = [sp.category for sp, _sec, _score in results]
        self.assertIn("ptitsa", cats)

    def test_search_empty(self):
        self.assertEqual(search(self.catalog, "абракадабраxyz"), [])

    def test_search_new_topics(self):
        for query, slug in (("варроа зимовка", "pchely"),
                            ("хомут упряжь", "loshadi"),
                            ("электропастух", "pastbishche-i-vypas"),
                            ("куриный помёт", "navoz-i-pomet"),
                            ("рассада закаливание", "teplitsa-i-rassada"),
                            ("себестоимость яйца", "dengi-hozyaystva")):
            results = search(self.catalog, query)
            self.assertTrue(results, query)
            slugs = [sp.slug for sp, _sec, _score in results]
            self.assertIn(slug, slugs, query)


class JournalTest(unittest.TestCase):
    def test_journal_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "journal.jsonl")
            journal_add("Отёл ожидается в марте", "korovy", path=path)
            journal_add("Посеял морковь", path=path)
            entries = journal_read(path=path)
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["species"], "korovy")
            self.assertIn("морковь", entries[1]["text"])


if __name__ == "__main__":
    unittest.main()
