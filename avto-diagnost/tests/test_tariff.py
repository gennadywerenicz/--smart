import unittest
from datetime import datetime, timedelta

from avto.core import list_methods, load_catalog
from avto.tariff import (accept_commercial, can_start_case, choose_brand,
                         load_state, register_case,
                         normalize_brand, save_state, sto_payment,
                         visible_methods)


class TestTariff(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())
        self.now = datetime(2026, 12, 23, 9, 0)

    def test_brand_aliases(self):
        self.assertEqual(normalize_brand("опель"), "Opel")
        self.assertEqual(normalize_brand("VW"), "Volkswagen")
        self.assertEqual(normalize_brand("мерседес"), "Mercedes-Benz")
        self.assertIsNone(normalize_brand("Запорожец"))

    def test_home_one_brand_general_always(self):
        state = {"mode": "home", "brand": None, "brand_changed_at": "",
                 "commercial_accepted_at": ""}
        visible = visible_methods(self.methods, state)
        names = {m.filename for m in visible}
        self.assertIn("bazovye-proverki.md", names)
        self.assertIn("zaryadka-12v.md", names)
        self.assertNotIn("kitayskie-ev-indeks.md", names)
        self.assertNotIn("premium-ponoshennyy.md", names)

    def test_home_brand_opens_its_methods(self):
        state = {"mode": "home", "brand": None, "brand_changed_at": "",
                 "commercial_accepted_at": ""}
        choose_brand(state, "BYD", now=self.now)
        names = {m.filename for m in visible_methods(self.methods, state)}
        self.assertIn("kitayskie-ev-indeks.md", names)
        self.assertNotIn("premium-ponoshennyy.md", names)

    def test_brand_change_once_30_days(self):
        state = {"mode": "home", "brand": None, "brand_changed_at": "",
                 "commercial_accepted_at": ""}
        choose_brand(state, "Opel", now=self.now)
        with self.assertRaises(ValueError):
            choose_brand(state, "Toyota", now=self.now + timedelta(days=29))
        choose_brand(state, "Toyota", now=self.now + timedelta(days=30))
        self.assertEqual(state["brand"], "Toyota")
        # Та же марка повторно не считается сменой.
        choose_brand(state, "Toyota", now=self.now + timedelta(days=31))

    def test_commercial_all_brands(self):
        state = {"mode": "home", "brand": "Opel",
                 "brand_changed_at": self.now.isoformat(),
                 "commercial_accepted_at": ""}
        accept_commercial(state, now=self.now)
        self.assertEqual(len(visible_methods(self.methods, state)),
                         len(self.methods))
        # В коммерческом режиме смена марки не ждёт 30 дней.
        choose_brand(state, "BYD", now=self.now)

    def test_state_roundtrip(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tariff.json"
            state = {"mode": "home", "brand": None, "brand_changed_at": "",
                     "commercial_accepted_at": ""}
            choose_brand(state, "опель", now=self.now)
            save_state(state, path)
            loaded = load_state(path)
            self.assertEqual(loaded["brand"], "Opel")
            self.assertEqual(loaded["mode"], "home")

    def test_one_case_per_week_home(self):
        state = {"mode": "home", "brand": "Opel", "brand_changed_at": "",
                 "commercial_accepted_at": "", "case_method": "",
                 "case_started_at": ""}
        register_case(state, "zapusk-starter.md", now=self.now)
        # Ту же неисправность можно продолжать всю неделю.
        register_case(state, "zapusk-starter.md",
                      now=self.now + timedelta(days=3))
        # Другую в течение недели нельзя.
        ok, allowed = can_start_case(state, "zazhiganie.md",
                                     now=self.now + timedelta(days=6))
        self.assertFalse(ok)
        self.assertEqual(allowed, self.now + timedelta(days=7))
        with self.assertRaises(ValueError):
            register_case(state, "zazhiganie.md",
                          now=self.now + timedelta(days=6))
        # Через неделю можно новую.
        register_case(state, "zazhiganie.md",
                      now=self.now + timedelta(days=7))
        self.assertEqual(state["case_method"], "zazhiganie.md")

    def test_safety_and_basic_always(self):
        state = {"mode": "home", "brand": "Opel", "brand_changed_at": "",
                 "commercial_accepted_at": "", "case_method": "",
                 "case_started_at": ""}
        register_case(state, "zapusk-starter.md", now=self.now)
        for exempt in ("bazovye-proverki.md", "hv-bezopasnost.md"):
            ok, _ = can_start_case(state, exempt,
                                   now=self.now + timedelta(days=1))
            self.assertTrue(ok)
            register_case(state, exempt, now=self.now + timedelta(days=1))
        # Освобождённые не съедают и не сбрасывают недельный кейс.
        self.assertEqual(state["case_method"], "zapusk-starter.md")

    def test_commercial_no_case_limit(self):
        state = {"mode": "home", "brand": "Opel", "brand_changed_at": "",
                 "commercial_accepted_at": "", "case_method": "",
                 "case_started_at": ""}
        register_case(state, "zapusk-starter.md", now=self.now)
        accept_commercial(state, now=self.now)
        register_case(state, "zazhiganie.md", now=self.now)
        register_case(state, "toplivo-benzin.md", now=self.now)

    def test_sto_payment_examples(self):
        # Доход 10 000: 1% = 100, платится подписка 120.
        self.assertEqual(sto_payment(10000, 1)["payment_byn"], 120)
        # Доход 30 000: 1% = 300, подписка засчитана.
        self.assertEqual(sto_payment(30000, 1)["payment_byn"], 300)
        # Доход 100 000: 1% = 1000, потолок 500 за место.
        self.assertEqual(sto_payment(100000, 1)["payment_byn"], 500)
        # Два места: подписка 210, потолок 1000.
        r = sto_payment(10000, 2)
        self.assertEqual(r["subscription_byn"], 210)
        self.assertEqual(r["payment_byn"], 210)
        self.assertEqual(sto_payment(200000, 2)["payment_byn"], 1000)
        with self.assertRaises(ValueError):
            sto_payment(-1, 1)
        with self.assertRaises(ValueError):
            sto_payment(10000, 0)


if __name__ == "__main__":
    unittest.main()
