import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from avto.core import (Protocol, RepairJournal, ascii_waveform,
                       extract_checklist, filter_methods, list_methods,
                       list_oscillograms, load_catalog, parasitic_draw,
                       render_oscillogram, search_by_symptom, search_methods,
                       sections, voltage_drop)


class TestCatalog(unittest.TestCase):
    def setUp(self):
        self.catalog = load_catalog()
        self.methods = list_methods(self.catalog)

    def test_methods_exist(self):
        self.assertGreaterEqual(len(self.methods), 10)

    def test_hv_safety_first(self):
        self.assertEqual(self.methods[0].filename, "hv-bezopasnost.md")

    def test_filter_benzin_map(self):
        found = filter_methods(self.methods, "benzin", "troitsya")
        names = [m.filename for m in found]
        self.assertIn("inzhektor-map.md", names)
        self.assertNotIn("dizel-toplivo.md", names)
        self.assertNotIn("ev-zaryadka.md", names)

    def test_filter_ev_charge(self):
        found = filter_methods(self.methods, "ev", "ne-zaryazhaetsya")
        names = [m.filename for m in found]
        self.assertIn("ev-zaryadka.md", names)
        self.assertIn("hv-bezopasnost.md", names)

    def test_search_map(self):
        found = search_methods(self.methods, "MAP")
        self.assertTrue(any(m.filename == "inzhektor-map.md" for m in found))


class TestChecklist(unittest.TestCase):
    def test_extract_from_check_section(self):
        text = ("# T\n\n## Подготовка\n\n1. Не шаг\n\n"
                "## Чек-лист\n\n1. Первый шаг\n   продолжение\n2. Второй шаг\n\n"
                "## Итог\n\n1. Тоже не шаг\n")
        steps = extract_checklist(text)
        self.assertEqual(len(steps), 2)
        self.assertIn("продолжение", steps[0])

    def test_sections(self):
        secs = sections("# T\n\nввод\n\n## Раздел\n\nтело\n")
        self.assertEqual(secs[-1][0], "Раздел")


class TestProtocol(unittest.TestCase):
    def test_save_and_render(self):
        proto = Protocol("ДВС бензин", "Троит", "Инжектор и MAP")
        proto.add("Проверить MAP", "отклонение", "55 кПа на холостых")
        proto.add("Проверить питание", "норма")
        with tempfile.TemporaryDirectory() as tmp:
            path = proto.save(tmp)
            text = path.read_text(encoding="utf-8")
        self.assertIn("Отклонений найдено: 1", text)
        self.assertIn("55 кПа", text)


if __name__ == "__main__":
    unittest.main()


class TestMethodTemplate(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_all_catalog_files_exist(self):
        catalog = load_catalog()
        names = {m.filename for m in self.methods}
        for fn in catalog["methods"]:
            self.assertIn(fn, names, fn)

    def test_template_sections(self):
        for m in self.methods:
            text = m.text()
            for sec in ("## Когда применять", "## Чек-лист",
                        "## Типовые неисправности",
                        "## Подтверждение перед заменой"):
                self.assertIn(sec, text, f"{m.filename}: нет {sec}")
            self.assertGreaterEqual(len(extract_checklist(text)), 4, m.filename)

    def test_fuses_first(self):
        basic = [m for m in self.methods if m.filename == "bazovye-proverki.md"][0]
        text = basic.text().lower()
        for word in ("предохранител", "под нагрузкой", "падение напряжения",
                     "окисление", "почему сгорел"):
            self.assertIn(word, text)

    def test_battery_cell_norms(self):
        bat = [m for m in self.methods if m.filename == "batarei-yacheyki.md"][0]
        text = bat.text()
        for word in ("NiMH", "LFP", "NMC", "разбежк"):
            self.assertIn(word, text)

    def test_erev_vehicle(self):
        catalog = load_catalog()
        self.assertIn("erev", [v["id"] for v in catalog["vehicle_types"]])
        found = filter_methods(self.methods, "erev", "net-ready")
        self.assertTrue(any(m.filename == "batarei-yacheyki.md" for m in found))


class TestTnvdMethods(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_tnvd_filter_and_search(self):
        found = filter_methods(self.methods, "dizel", "tnvd")
        names = [m.filename for m in found]
        for fn in ("tnvd-mehanicheskie.md", "tnvd-vp44-elektronnye.md",
                   "tnvd-remont-razborka.md"):
            self.assertIn(fn, names)
        self.assertTrue(any(m.filename == "tnvd-vp44-elektronnye.md"
                            for m in search_methods(self.methods, "VP44")))
        self.assertTrue(any(m.filename == "tnvd-mehanicheskie.md"
                            for m in search_methods(self.methods, "W123")))

    def test_tnvd_content(self):
        texts = {m.filename: m.text() for m in self.methods}
        for word in ("момент начала подачи", "цикловая подача", "холостые",
                     "максимальные обороты", "lda"):
            self.assertIn(word, texts["tnvd-mehanicheskie.md"].lower())
        for word in ("vp44", "psg", "электронная педаль", "датчик подъёма иглы"):
            self.assertIn(word, texts["tnvd-vp44-elektronnye.md"].lower())
        for word in ("разборка", "дефектовка", "стенд", "тест-план"):
            self.assertIn(word, texts["tnvd-remont-razborka.md"].lower())


class TestEbuMethods(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_ebu_filter_and_search(self):
        found = filter_methods(self.methods, "dizel", "ebu")
        names = [m.filename for m in found]
        for fn in ("ebu-modeli-processory.md", "ebu-ne-polozhit.md"):
            self.assertIn(fn, names)
        self.assertTrue(any(m.filename == "ebu-modeli-processory.md"
                            for m in search_methods(self.methods, "EDC17")))
        self.assertTrue(any(m.filename == "ebu-ne-polozhit.md"
                            for m in search_methods(self.methods, "контрольные суммы")))

    def test_ebu_content(self):
        texts = {m.filename: m.text() for m in self.methods}
        main = texts["ebu-modeli-processory.md"].lower()
        for word in ("tricore", "mpc5xx", "aurix", "bench", "bootmode",
                     "virtual read", "полный бэкап", "можно тюнить",
                     "с оговорками", "нельзя"):
            self.assertIn(word, main)
        brick = texts["ebu-ne-polozhit.md"].lower()
        for word in ("нет полного бэкапа", "стабилизатор", "контрольная сумма",
                     "чужая прошивка", "virtual read", "если блок уже положили"):
            self.assertIn(word, brick)


class TestEbuRazborka(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_razborka_filter_search_content(self):
        found = filter_methods(self.methods, "benzin", "ebu")
        self.assertIn("ebu-s-razborki.md", [m.filename for m in found])
        self.assertTrue(any(m.filename == "ebu-s-razborki.md"
                            for m in search_methods(self.methods, "разборки")))
        text = [m for m in self.methods
                if m.filename == "ebu-s-razborki.md"][0].text().lower()
        for word in ("ставится сразу", "привязать", "eeprom",
                     "не трогать", "кирпич", "component protection",
                     "fbs4", "cas4"):
            self.assertIn(word, text)


class TestVp44TipovayaDetal(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_vp44_filter_search_content(self):
        found = filter_methods(self.methods, "dizel", "tnvd")
        self.assertIn("vp44-tipovaya-detal.md", [m.filename for m in found])
        for query in ("мосфет", "PSG16", "X17DTL", "P1664"):
            self.assertTrue(any(m.filename == "vp44-tipovaya-detal.md"
                                for m in search_methods(self.methods, query)),
                            query)
        text = [m for m in self.methods
                if m.filename == "vp44-tipovaya-detal.md"][0].text().lower()
        for word in ("шильдик", "psg5", "psg16", "мосфет клапана подачи",
                     "датчик угла", "клапан момента", "поршень опережения",
                     "радиальные плунжеры", "парка беларуси", "p1630",
                     "01318", "что нельзя", "стенд", "калибровка"):
            self.assertIn(word, text)


class TestHvBlokiBms(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_hv_bloki_filter_search_content(self):
        found = filter_methods(self.methods, "ev", "hv-bloki")
        self.assertIn("hv-bloki-bms-razborka.md", [m.filename for m in found])
        self.assertTrue(any(m.filename == "hv-bloki-bms-razborka.md"
                            for m in search_methods(self.methods, "BMS")))
        text = [m for m in self.methods
                if m.filename == "hv-bloki-bms-razborka.md"][0].text().lower()
        for word in ("bms", "инвертор", "dc-dc", "obc", "vcu/hcu",
                     "с разборки", "привязать", "не трогать",
                     "пиропатрон", "резольвер", "hv-bezopasnost"):
            self.assertIn(word, text)


class TestPremiumPonoshennyy(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_premium_filter_search_content(self):
        found = filter_methods(self.methods, "benzin", "premium")
        self.assertIn("premium-ponoshennyy.md", [m.filename for m in found])
        for query in ("W140", "W220", "Q8", "Range Rover", "Cayenne",
                      "Lexus LS", "Airmatic", "ABC"):
            self.assertTrue(any(m.filename == "premium-ponoshennyy.md"
                                for m in search_methods(self.methods, query)),
                            query)
        text = [m for m in self.methods
                if m.filename == "premium-ponoshennyy.md"][0].text().lower()
        for word in ("w140", "w220", "w221", "audi a8", "q7", "q8",
                     "bmw 7", "range rover", "porsche cayenne", "lexus ls",
                     "airmatic", "abc", "sam", "eis", "cas", "kessy",
                     "becm", "most", "component protection", "утечка тока",
                     "с разборки", "привязать", "не трогать", "кирпич",
                     "полный скан", "что нельзя"):
            self.assertIn(word, text)


class TestRodnoySoftPribory(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_rodnoy_soft_filter_search_content(self):
        found = filter_methods(self.methods, "benzin", "rodnoy-soft")
        self.assertIn("rodnoy-soft-pribory.md", [m.filename for m in found])
        for query in ("ODIS", "XENTRY", "ISTA", "Techstream", "CONSULT",
                      "CAN CLiP", "DiagBox", "GDS2", "FDRS", "MDARS",
                      "MUT-III", "HDS", "VIDA", "SDD", "PIWIS", "wiTECH",
                      "SSM4", "SDT-II", "Toolbox", "SDP3", "INSITE",
                      "Launch", "Autel", "Scanmatik"):
            self.assertTrue(any(m.filename == "rodnoy-soft-pribory.md"
                                for m in search_methods(self.methods, query)),
                            query)
        text = [m for m in self.methods
                if m.filename == "rodnoy-soft-pribory.md"][0].text().lower()
        for word in ("odis service", "vas 6154a", "xentry", "sdconnect",
                     "ista+", "icom next", "techstream", "consult iii plus",
                     "can clip", "diagbox", "gds2", "mdi2", "ids", "fdrs",
                     "hyundai", "kia", "mdars", "mut-iii", "i-hds", "vida",
                     "pathfinder", "piwis", "witech", "ssm4", "sdt-ii",
                     "lada", "geely", "belgee", "byd", "tesla toolbox",
                     "man-cats", "volvo tech tool", "scania sdp3",
                     "daf davie", "iveco easy", "cummins insite",
                     "webasto", "eberspächer", "sfd", "geko", "scn", "fbs",
                     "component protection", "security gateway",
                     "vcds", "forscan", "multiecuscan", "pyren", "op-com",
                     "launch x-431", "autel", "bosch kts", "texa", "g-scan",
                     "elm327", "openport", "scanmatik", "клон vci",
                     "что нельзя", "полный скан"):
            self.assertIn(word, text)



class TestJournalSymptomOscCalcBuycheck(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_repair_journal_with_protocol(self):
        proto = Protocol("ДВС дизель", "Не заводится", "ТНВД VP44",
                         car="Astra G 1999 X17DTL",
                         complaint="крутит, но не заводится")
        proto.add("Проверить питание PSG", "отклонение", "0 В на питании")
        proto.add("Проверить массы", "норма", "0,02 В под нагрузкой")
        with tempfile.TemporaryDirectory() as tmp:
            journal = RepairJournal(tmp)
            entry = journal.add_protocol(
                proto, conclusion="обрыв питания", parts="ремонт жгута",
                cost="25 BYN")
            self.assertEqual(entry["deviations"], 1)
            self.assertTrue(Path(entry["protocol"]).exists())
            self.assertTrue(journal.summary_path.exists())
            self.assertEqual(len(journal.entries()), 1)
            self.assertEqual(len(journal.search("Astra")), 1)
            self.assertIn("обрыв питания", journal.render())
            self.assertIn("Astra G", Path(entry["protocol"]).read_text(
                encoding="utf-8"))

    def test_search_by_symptom_free_words(self):
        found = search_by_symptom(
            self.methods, "крутит, но не заводится, дыма нет",
            vehicle="dizel")
        self.assertTrue(found)
        names = [item["method"].filename for item in found]
        self.assertTrue(any(name in names for name in (
            "dizel-toplivo.md", "zapusk-starter.md", "bazovye-proverki.md",
            "tnvd-vp44-elektronnye.md", "vp44-tipovaya-detal.md")))
        found2 = search_by_symptom(self.methods, "разряжается за ночь")
        self.assertIn("utechka-toka.md",
                      [item["method"].filename for item in found2])

    def test_ascii_oscillograms(self):
        names = [key for key, _ in list_oscillograms()]
        for key in ("kolenval-induktivnyy", "holl", "forsunka", "katushka",
                    "lambda", "map", "can", "shim", "pedal"):
            self.assertIn(key, names)
            text = render_oscillogram(key)
            self.assertIn("*", text)
            self.assertIn("время ->", text)
        self.assertIn("*", ascii_waveform([0, 5, 5, 0, 0, 5]))

    def test_calculators(self):
        drop = voltage_drop(40, length_m=2.5, cross_section_mm2=16)
        self.assertGreater(drop["drop_v"], 0.2)
        self.assertLess(drop["drop_v"], 0.25)
        drop_r = voltage_drop(10, resistance_ohm=0.02)
        self.assertAlmostEqual(drop_r["drop_v"], 0.2)
        leak = parasitic_draw(85, battery_ah=60)
        self.assertAlmostEqual(leak["ah_per_day"], 2.04)
        self.assertLess(leak["days_to_reserve"], 15)
        self.assertIn("много", leak["verdict"])

    def test_buycheck_method(self):
        found = filter_methods(self.methods, "benzin", "pokupka")
        self.assertIn("proverka-pered-pokupkoy.md",
                      [m.filename for m in found])
        text = [m for m in self.methods
                if m.filename == "proverka-pered-pokupkoy.md"][0].text().lower()
        for word in ("vin", "холодный пуск", "полный скан", "srs",
                     "пневма", "батарея", "поездка", "итог деньгами",
                     "журнал"):
            self.assertIn(word, text)


class TestDopOborudovanieGbo(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_dop_filter_search_content(self):
        found = filter_methods(self.methods, "benzin", "dop-oborudovanie")
        names = [m.filename for m in found]
        for fn in ("dop-signalizacii-avtozapusk.md",
                   "dop-multimedia-kamery-svet-farkop.md",
                   "dop-komfort-bezopasnost.md", "gbo-diagnostika.md"):
            self.assertIn(fn, names)
        found_gbo = filter_methods(self.methods, "benzin", "gbo")
        self.assertIn("gbo-diagnostika.md",
                      [m.filename for m in found_gbo])
        for query, fn in (("StarLine", "dop-signalizacii-avtozapusk.md"),
                          ("автозапуск", "dop-signalizacii-avtozapusk.md"),
                          ("фаркоп", "dop-multimedia-kamery-svet-farkop.md"),
                          ("парктроник", "dop-multimedia-kamery-svet-farkop.md"),
                          ("TPMS", "dop-komfort-bezopasnost.md"),
                          ("ГБО", "gbo-diagnostika.md"),
                          ("Digitronic", "gbo-diagnostika.md")):
            self.assertTrue(any(m.filename == fn for m in
                                search_methods(self.methods, query)), query)
        texts = {m.filename: m.text().lower() for m in self.methods}
        for word in ("starline", "pandora", "автозапуск", "иммобилайзер",
                     "метка", "gsm", "резервирование", "минусы", "нельзя"):
            self.assertIn(word, texts["dop-signalizacii-avtozapusk.md"])
        for word in ("магнитолы", "камера", "парктроник", "фаркоп",
                     "13 pin", "led", "минусы", "нельзя"):
            self.assertIn(word, texts["dop-multimedia-kamery-svet-farkop.md"])
        for word in ("круиз", "tpms", "hud", "лебёдка", "плюсы", "минусы"):
            self.assertIn(word, texts["dop-komfort-bezopasnost.md"])
        for word in ("гбо", "lpg", "cng", "редуктор", "форсунки",
                     "окупаемость", "запах", "нельзя"):
            self.assertIn(word, texts["gbo-diagnostika.md"])


class TestKitayskieEv(unittest.TestCase):
    def setUp(self):
        self.methods = list_methods(load_catalog())

    def test_kitay_filter_search_content(self):
        found = filter_methods(self.methods, "ev", "kitay-ev")
        names = [m.filename for m in found]
        for fn in ("kitayskie-ev-indeks.md", "kitayskie-ev-marki-modeli.md",
                   "kitayskie-ev-zaryadka-gbt-ccs.md",
                   "kitayskie-ev-diagnostika-remont.md"):
            self.assertIn(fn, names)
        for query in ("BYD", "Zeekr", "Voyah", "Li Auto", "GB/T", "Blade",
                      "переходник", "Malanka"):
            self.assertTrue(any(m.filename.startswith("kitayskie-ev")
                                for m in search_methods(self.methods, query)),
                            query)
        texts = {m.filename: m.text().lower() for m in self.methods}
        for word in ("byd", "zeekr", "voyah", "li auto", "gb/t", "ccs2",
                     "lfp", "bms", "изоляц", "hv-bezopasnost"):
            self.assertIn(word, texts["kitayskie-ev-indeks.md"]
                          + texts["kitayskie-ev-marki-modeli.md"]
                          + texts["kitayskie-ev-zaryadka-gbt-ccs.md"]
                          + texts["kitayskie-ev-diagnostika-remont.md"])
