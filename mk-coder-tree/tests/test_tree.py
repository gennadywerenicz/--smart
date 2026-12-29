# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mktree.catalog import BRICKS
from mktree.engine import (AnswerError, answer, current, gate, new_state,
                           queue_missing_joint_decisions, run_answers)
from mktree.render import packet_text, tz_text, write_project

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def answers(name):
    with open(os.path.join(ROOT, "examples", name), encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]


class TreeTest(unittest.TestCase):
    def test_branching_diverges_by_class(self):
        # Настоящее ветвление: класс определяет следующий вопрос и кирпичи,
        # а не показывает общую карточку цели всем подряд.
        seen = {}
        for token, name in [("1", "controller"), ("2", "generator"),
                            ("3", "logger"), ("4", "gateway"), ("5", "protection")]:
            st = new_state(name)
            answer(st, token)
            answer(st, "д")  # вариант состояний
            nxt = current(st)
            seen[name] = nxt["id"] if nxt["type"] == "node" else nxt["brick"]
        self.assertEqual(seen["controller"], "controlled_object")
        self.assertEqual(seen["generator"], "signal_kind")
        self.assertEqual(seen["logger"], "logger")  # вариант кирпича логгера
        self.assertEqual(seen["gateway"], "gateway_a")
        self.assertEqual(seen["protection"], "protection_interlock")
        self.assertEqual(len(set(seen.values())), 5)

    def test_variant_reject_offers_next_and_records(self):
        st = new_state("t")
        run_answers(st, ["1", "н"])  # отклонить первый вариант состояний
        item = current(st)
        self.assertEqual(item["type"], "variant")
        self.assertEqual(item["index"], 1)
        answer(st, "д")
        self.assertEqual(st["bricks"]["state_machine"]["rejected"], [0])
        self.assertEqual(st["bricks"]["state_machine"]["approved"], 1)
        self.assertIn("Отклонён владельцем", tz_text(st))

    def test_all_variants_rejected_blocks_gate(self):
        st = new_state("t")
        run_answers(st, ["1", "н", "н", "н", "н", "н"])
        ok, reasons = gate(st)
        self.assertFalse(ok)
        self.assertTrue(any("Все варианты" in r for r in reasons))

    def test_variant_dependency_asks_interface(self):
        # Внешний ADC тянет интерфейс: стык не теряется.
        st = new_state("t")
        # контроллер, состояния д, вентилятор д, цифры, температура,
        # ADC: отклонить два варианта, утвердить внешний
        run_answers(st, ["1", "д", "1", "д", "3", "25000", "2",
                         "1", "н", "н", "д"])
        item = current(st)
        self.assertEqual(item["type"], "variant")
        self.assertEqual(item["brick"], "i2c_spi")

    def test_long_paragraph_rejected_state_unchanged(self):
        st = new_state("t")
        with self.assertRaises(AnswerError):
            answer(st, "контроллер вентилятора по температуре с кучей нюансов "
                       "и безопасным состоянием и аварией и связью и всем сразу")
        self.assertEqual(current(st)["id"], "purpose")
        self.assertEqual(st["path"], [])

    def test_vague_and_wrong_unit_and_range_rejected(self):
        st = new_state("t")
        run_answers(st, ["1", "д", "1", "д"])  # дошли до тока вентилятора
        for bad in ["быстро", "3 В", "999", "3,5,2", ""]:
            with self.assertRaises(AnswerError, msg=bad):
                answer(st, bad)
        answer(st, "3 А")
        self.assertEqual(st["params"]["output_current_a"]["value"], 3)

    def test_unknown_blocks_but_continues(self):
        st = new_state("t")
        answer(st, "не знаю")
        self.assertTrue(st["blockers"])
        self.assertFalse(gate(st)[0])
        self.assertIsNotNone(current(st))  # независимые ветки продолжаются

    def test_back_restores_question(self):
        st = new_state("t")
        answer(st, "1")
        answer(st, "назад")
        self.assertEqual(current(st)["id"], "purpose")
        self.assertEqual(st["bricks"], {})

    def test_three_examples_open_gate_and_differ(self):
        brick_sets = []
        for name in ["ntc-fan.answers.txt", "pwm-generator-auto.answers.txt",
                     "can-logger.answers.txt"]:
            st = new_state(name)
            run_answers(st, answers(name))
            ok, reasons = gate(st)
            self.assertTrue(ok, "%s: %s" % (name, reasons))
            self.assertEqual(current(st), None)
            brick_sets.append(set(st["bricks"]))
            packet = packet_text(st)
            self.assertNotIn("СТОП", packet)
            self.assertLess(len(packet), 9000)  # пакет слабой модели малый
        # Три проекта — три разных набора кирпичей, а не одна форма.
        self.assertIn("adc_sensor", brick_sets[0])
        self.assertIn("encoder", brick_sets[1])
        self.assertIn("can", brick_sets[2])
        self.assertNotEqual(brick_sets[0], brick_sets[1])
        self.assertNotEqual(brick_sets[1], brick_sets[2])

    def test_packet_contains_only_approved(self):
        st = new_state("t")
        run_answers(st, answers("ntc-fan.answers.txt"))
        packet = packet_text(st)
        for bid in BRICKS:
            if bid not in st["bricks"]:
                self.assertNotIn("`%s`" % bid, packet)

    def test_cross_problems(self):
        # Диагностика по связи без связи и авария быстрее периода без HW защиты.
        st = new_state("t")
        toks = answers("pwm-generator-auto.answers.txt")
        run_answers(st, toks)
        self.assertTrue(gate(st)[0])
        st["params"]["fault_time_ms"]["value"] = 1
        st["params"]["control_period_ms"]["value"] = 100
        ok, reasons = gate(st)
        self.assertFalse(ok)
        self.assertTrue(any("быстрее периода" in r for r in reasons))

    def test_old_project_migrates_with_only_joint_questions(self):
        st = new_state("old")
        run_answers(st, answers("pwm-generator-auto.answers.txt"))
        self.assertTrue(gate(st)[0])
        # Состояние до v30: решений стыков в пути ещё нет.
        st["path"] = [x for x in st["path"] if x["node"] not in
                      ("pwm_command_source", "diagnostics_writer")]
        st["queue"] = []
        ok, reasons = gate(st)
        self.assertFalse(ok)
        self.assertTrue(any("источник команды PWM" in r for r in reasons))
        self.assertTrue(any("кто пишет diagnostics" in r for r in reasons))
        self.assertEqual(queue_missing_joint_decisions(st),
                         ["pwm_command_source", "diagnostics_writer"])
        self.assertEqual([q["id"] for q in st["queue"]],
                         ["pwm_command_source", "diagnostics_writer"])
        run_answers(st, ["1", "1"])  # сохранённые настройки; пишет App
        self.assertTrue(gate(st)[0], gate(st)[1])

    def test_skeleton_compiles_and_host_tests_pass(self):
        if not shutil.which("cc"):
            self.skipTest("нет cc")
        st = new_state("ntc-fan")
        run_answers(st, answers("ntc-fan.answers.txt"))
        with tempfile.TemporaryDirectory() as tmp:
            write_project(st, tmp)
            out = subprocess.run(["make", "-C", os.path.join(tmp, "firmware"), "test"],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("host tests OK", out.stdout)

    def test_catalog_every_brick_complete(self):
        for bid, b in BRICKS.items():
            self.assertGreaterEqual(len(b["variants"]), 2, bid)
            for field in ["purpose", "when", "not_when", "io", "mcu_rule",
                          "forbidden", "safe"]:
                self.assertTrue(b[field], "%s.%s" % (bid, field))
            self.assertTrue(b["tests"], bid)


if __name__ == "__main__":
    unittest.main()
