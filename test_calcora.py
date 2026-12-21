import unittest
from decimal import Decimal as D
import fakeredis

from dialog import reply
from payroll import calculate


def example(salary="2000", **changes):
    data = dict(salary=salary, norm=20, worked=20, bonus=0, leave=0,
                sick=0, children=0, advance=0)
    data.update(changes)
    return calculate({k: D(v) for k, v in data.items()})


class PayrollTests(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(example("1308")["База налога"], 1092)
        self.assertEqual(example("1308.01")["База налога"], D("1308.01"))

    def test_children(self):
        self.assertEqual(example(children=1)["База налога"], 1937)
        self.assertEqual(example(children=2)["База налога"], 1760)
        self.assertEqual(example("100", children=2)["База налога"], 0)

    def test_sick(self):
        for years, benefit in [(9, 160), (10, 200)]:
            r = example(worked=18, sick=2, daily=100, years=years)
            self.assertEqual(r["Больничный"], benefit)
            self.assertEqual(r["Взнос работника (1%)"], 18)
            self.assertEqual(r["База налога"], 1800 + benefit)

    def test_vacation(self):
        r = example(worked=15, annual=35520, leave=7)
        self.assertEqual(r["Отпускные"], 700)
        self.assertEqual(r["Всего начислено"], 2200)

    def test_rounding(self):
        self.assertEqual(example("2000.50")["Взнос работника (1%)"], D("20.01"))


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.db = fakeredis.FakeRedis(decode_responses=True)

    def send(self, line):
        return reply(self.db, 1, line)

    def test_input(self):
        self.send("/calc")
        for bad in ["-3", "NaN", "1.555", "1e2"]:
            self.assertIn("диапазоне", self.send(bad))
        self.send("2000,50")
        self.send("20")
        self.assertIn("диапазоне", self.send("21"))
        self.assertIn("по графику", self.send("/back"))
        self.send("/cancel")
        self.assertIn("/calc", self.send("20"))

    def test_full(self):
        for value in "/calc 2000 20 13 200 7 35520 2 100 9 2 0 500".split():
            result = self.send(value)
        self.assertIn("Остаток к выплате  1562.40", result)

    def test_history(self):
        for _ in range(6):
            for value in "/calc 2000 20 20 200 0 0 1 0 500".split():
                result = self.send(value)
            self.assertIn("Остаток к выплате  1400.19", result)
        self.assertEqual(self.send("/history").count("№"), 5)
        self.assertEqual(self.db.llen("calcora:1:history"), 5)
        self.assertGreater(self.db.ttl("calcora:1:history"), 0)
        self.assertEqual(reply(self.db, 2, "/history"), "История пуста.")
        self.send("/clear")
        self.assertIn("№5", self.send("/history"))
        self.send("/clear")
        self.send("✅ Да, удалить")
        self.assertEqual(self.send("/history"), "История пуста.")

