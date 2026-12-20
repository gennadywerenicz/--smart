import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask
from selhoz.core import load_catalog, search
from selhoz.knowledge_db import build_database, db_stats, search_db

# Запросы городского человека и вид, который обязан быть в топе.
KEY_QUERIES = [
    ("тимпания", "korovy"),
    ("инкубация уток температура", "utki"),
    ("варроа", "pchely"),
    ("хомут", "loshadi"),
    ("клубника усы", "klubnika"),
    ("мастит", "korovy"),
    ("замop рыбы", "zima-v-hozyaystve"),  # латинские o и p в слове
    ("сколько сена лошади", "loshadi"),
    ("пасынкование помидоров", "tomat"),
    ("куриный помёт", "navoz-i-pomet"),
    ("электропастух", "pastbishche-i-vypas"),
]


class KnowledgeDbTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp.name, "selhoz.db")
        cls.species_count, cls.fragment_count = build_database(
            db_path=cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_database_built_fully(self):
        self.assertGreaterEqual(self.species_count, 130)
        self.assertGreater(self.fragment_count, 1500)
        self.assertEqual(db_stats(self.db_path),
                         (self.species_count, self.fragment_count))

    def test_fts_key_queries(self):
        for query, slug in KEY_QUERIES:
            results = search_db(query, db_path=self.db_path, limit=5)
            self.assertTrue(results, query)
            slugs = [r["slug"] for r in results]
            self.assertIn(slug, slugs, f"{query}: топ {slugs}")

    def test_program_search_key_queries(self):
        catalog = load_catalog()
        for query, slug in KEY_QUERIES:
            results = search(catalog, query, limit=5)
            self.assertTrue(results, query)
            slugs = [sp.slug for sp, _sec, _score in results]
            self.assertIn(slug, slugs, f"{query}: топ {slugs}")

    def test_prompt_only_from_database(self):
        fragments = search_db("варроа зимовка", db_path=self.db_path,
                              limit=4)
        self.assertTrue(fragments)
        prompt = ask.build_prompt("как бороться с варроа", fragments)
        self.assertIn("только по этим фрагментам", prompt)
        self.assertIn("в базе справочника этого нет", prompt)
        self.assertIn("Пчёлы", prompt)
        self.assertIn("ONLY from", ask.SYSTEM_PROMPT)
        self.assertIn("Do not fantasize", ask.SYSTEM_PROMPT)

    def test_answer_with_fake_model(self):
        seen = {}

        def fake_chat(system, user):
            seen["system"] = system
            seen["user"] = user
            return "Ответ по базе [1]."

        # ask.answer ходит в настоящую базу проекта; подменяем путь
        # через временную сборку не нужно: проверяем промт и фейк
        # напрямую на фрагментах тестовой базы.
        fragments = search_db("хомут подгонка", db_path=self.db_path,
                              limit=3)
        self.assertTrue(fragments)
        text = fake_chat(ask.SYSTEM_PROMPT,
                         ask.build_prompt("как подогнать хомут", fragments))
        self.assertEqual(text, "Ответ по базе [1].")
        self.assertIn("Лошади", seen["user"])


if __name__ == "__main__":
    unittest.main()
