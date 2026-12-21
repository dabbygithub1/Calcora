import unittest
from unittest.mock import Mock, patch
from receipt import receipt
from types import SimpleNamespace
import fakeredis

from dialog import screen
from main import respond


class ExtraTests(unittest.TestCase):
    def setUp(self):
        self.db = fakeredis.FakeRedis(decode_responses=True)
        self.visit("/calc", "2000", "20", "20", "0", "0", "0", "0")

    def visit(self, *answers):
        for value in answers:
            result = screen(self.db, 1, value)[0]
        return result

    def test_all(self):
        self.assertIn("№1", self.visit("Доплаты и взносы", "2"))
        self.assertIn("№2", self.visit("80"))
        self.assertIn("200,00", self.visit("120"))
        result = self.visit("По часам вредности", "0,50", "80", "1%", "3%", "Да, применяет", "500")
        for line in ("Надбавка №2  120.00", "Всего начислено  2240.00", "Профсоюзный взнос  22.40",
                     "Накопительная пенсия  67.20", "База налога  2172.80", "Остаток к выплате  1345.54"):
            self.assertIn(line, result)
        self.assertIn("1845,54", self.visit("/explain"))

    def test_no_contract(self):
        self.assertIn("превышают", self.visit("Только взносы", "20000"))
        self.visit("/back")
        result = self.visit("Только взносы", "1", "Нет договора", "0")
        self.assertIn("Профсоюзный взнос  1.00", result)
        self.assertIn("1719.00", result)

    def test_no_relief(self):
        self.assertIn("диапазоне", self.visit("Только взносы", "Без профсоюза", "11%"))
        result = self.visit("3", "Не знаю", "0")
        self.assertIn("База налога  2000.00", result)
        self.assertIn("1660.00", result)

    def test_back(self):
        self.assertIn("диапазоне", self.visit("Только доплаты", "31"))
        self.assertIn("только эту надбавку", self.visit("1", "❓ Подсказка"))
        result = self.visit("90", "/back", "100", "40", "0")
        self.assertIn("Всего начислено  2140.00", result)

    def test_hours(self):
        self.visit("/hour", "10", "20", "0", "0", "Только доплаты", "0", "По часам вредности", "2")
        self.assertIn("диапазоне", self.visit("21"))
        self.assertIn("Всего начислено  240.00", self.visit("20", "0"))

    def test_sick(self):
        result = self.visit("/calc", "2000", "20", "18", "0", "0", "2", "100", "10", "0",
                            "Только взносы", "1%", "3", "Нет", "0")
        self.assertIn("Профсоюзный взнос  18.00", result)
        self.assertIn("Накопительная пенсия  54.00", result)
        self.assertIn("База налога  2000.00", result)

    def test_long_history(self):
        for _ in range(5):
            self.visit("/hour", "10", "160", "0", "0", "Только доплаты", "30", *(["150"] * 30), "0", "0")
        bot = Mock()
        respond(bot, self.db, SimpleNamespace(chat=SimpleNamespace(id=1), from_user=SimpleNamespace(id=1), text="/history"))
        self.assertEqual(bot.send_message.call_count, 1)
        self.assertIn("№5", bot.send_message.call_args.args[1])
        self.assertIn("Надбавка №30", self.visit("№5"))
        for call in bot.send_message.call_args_list:
            self.assertLess(len(call.args[1]), 4096)

    def test_pdf_appendix(self):
        self.visit("Только доплаты", "30", *(["100"] * 30), "40", "500")
        with patch("receipt.Canvas") as canvas:
            receipt(self.visit("№1"))
            canvas.return_value.showPage.assert_called_once()
            canvas.return_value.drawRightString.assert_any_call(551, 74, "3000,00")

    def test_validate_after_relief(self):
        self.visit("Только взносы", "1530", "10%")
        self.assertIn("превышают", self.visit("Нет"))
        self.assertIn("Остаток к выплате  16.00", self.visit("Да, применяет", "0"))

    def test_zero_hours(self):
        self.visit("/hour", "10", "0")
        self.assertIn("Процент от нуля", self.visit("15%"))
        self.visit("0", "0", "Только доплаты", "0")
        self.assertIn("невозможна", self.visit("20"))
