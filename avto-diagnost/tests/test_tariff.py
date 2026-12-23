import unittest
from datetime import datetime, timedelta

from avto.core import list_methods, load_catalog
from avto.tariff import (accept_commercial, can_start_case, choose_brand,
                         choose_car, filter_method_text, load_state,
                         parse_car_args, quarterly_report, register_case,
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

    def test_home_car_unlimited_faults(self):
        state = {"mode": "home", "car": None, "brand": None,
                 "car_changed_at": "", "commercial_accepted_at": ""}
        choose_car(state, "Opel", "Astra G", "1999", vin="W0L0TGF08X1234567",
                   now=self.now)
        self.assertNotIn("W0L0", str(state))  # VIN только хешем
        for i, fn in enumerate(["zapusk-starter.md", "zazhiganie.md",
                                "toplivo-benzin.md", "utechka-toka.md"]):
            ok, _ = can_start_case(state, fn, now=self.now)
            self.assertTrue(ok)
            register_case(state, fn, now=self.now)
        # Чужая машина раньше 30 дней запрещена, через 30 разрешена.
        with self.assertRaises(ValueError):
            choose_car(state, "Toyota", "Corolla", "2015",
                       now=self.now + timedelta(days=29))
        choose_car(state, "Toyota", "Corolla", "2015",
                   now=self.now + timedelta(days=30))
        self.assertEqual(state["car"]["brand"], "Toyota")

    def test_safety_and_basic_always(self):
        state = {"mode": "home", "car": None, "brand": None,
                 "car_changed_at": "", "commercial_accepted_at": ""}
        for exempt in ("bazovye-proverki.md", "hv-bezopasnost.md"):
            ok, _ = can_start_case(state, exempt, now=self.now)
            self.assertTrue(ok)
        names = {m.filename for m in visible_methods(self.methods, state)}
        self.assertIn("bazovye-proverki.md", names)
        self.assertIn("hv-bezopasnost.md", names)

    def test_brand_sections_home_vs_commercial(self):
        text = "# T\n\n## Общие проверки\nтекст\n\n## Opel/GM до PSA\nопель\n\n## Ford, Lincoln\nфорд\n"
        state = {"mode": "home", "car": None, "brand": None,
                 "car_changed_at": "", "commercial_accepted_at": ""}
        choose_car(state, "Opel", "Astra", "1999", now=self.now)
        home = filter_method_text(text, state)
        self.assertIn("Общие проверки", home)
        self.assertIn("Opel/GM", home)
        self.assertNotIn("Ford, Lincoln", home)
        accept_commercial(state, now=self.now)
        self.assertIn("Ford, Lincoln", filter_method_text(text, state))

    def test_parse_car_and_report(self):
        self.assertEqual(parse_car_args(["Land", "Rover", "Discovery", "2015"]),
                         ("Land Rover", "Discovery", "2015", ""))
        self.assertIn("Платёж 1%: 100 BYN", quarterly_report(10000, "2027 Q1"))
        self.assertIn("Платёж 1%: 0 BYN", quarterly_report(0))

    def test_commercial_no_limits(self):
        state = {"mode": "home", "car": None, "brand": None,
                 "car_changed_at": "", "commercial_accepted_at": ""}
        choose_car(state, "Opel", "Astra", "1999", now=self.now)
        accept_commercial(state, now=self.now)
        choose_car(state, "Toyota", "Corolla", "2015", now=self.now)
        register_case(state, "zazhiganie.md", now=self.now)
        self.assertEqual(len(visible_methods(self.methods, state)),
                         len(self.methods))

    def test_sto_payment_examples(self):
        # Первый год просто подписка, процент только при большом доходе.
        self.assertEqual(sto_payment(10000, 1)["payment_byn"], 120)
        self.assertEqual(sto_payment(30000, 1)["payment_byn"], 120)
        self.assertEqual(sto_payment(100000, 1)["payment_byn"], 500)
        # После первого года формула без порога.
        self.assertEqual(sto_payment(30000, 1, first_year=False)["payment_byn"], 300)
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
