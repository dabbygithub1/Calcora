import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fakeredis
from dialog import screen
from main import respond, render
from payroll import gross_for, calculate, simple_data


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.db = fakeredis.FakeRedis(decode_responses=True)

    def visit(self, *messages):
        for text in messages:
            result, self.rows = screen(self.db, 1, text)
        return result

    def test_quick(self):
        self.assertIn("1720.00", self.visit("⚡ Быстрый", "2000", "0"))

    def test_hint_and_topics(self):
        question = self.visit("/calc", "2000")
        self.assertIn("график", self.visit("❓ Подсказка"))
        self.visit("/help", "🌿 Отпуск и болезнь")
        self.assertEqual(self.visit("▶️ Продолжить"), question)

    def test_breakdown(self):
        result = self.visit("/quick", "2 000,00", "0")
        self.assertEqual(result.count("1720.00"), 1)
        self.assertIn("2000,00 − 20,00 − 260,00 = 1720,00", self.visit("🔎 Как посчитано?"))
        self.assertGreater(self.db.ttl("calcora:1:details"), 0)
        self.assertNotIn("1720", screen(self.db, 2, "/explain")[0])
        self.visit("/clear", "✅ Да, удалить")
        self.assertFalse(self.db.exists("calcora:1:details"))

    def test_advance_and_sick(self):
        self.visit("/calc", "2000", "20", "13", "200", "7", "35520", "2", "100", "9", "2", "Пропустить", "500")
        detail = self.visit("/explain")
        self.assertIn("1% от 2200,00", detail)
        self.assertIn("Осталось получить 1562,40", detail)

    def test_grouping(self):
        self.assertIn("диапазоне", self.visit("/quick", "20 00"))
        self.assertIn("детей", self.visit("1 850,50"))

    def test_hours(self):
        result = self.visit("⏱ По часам", "12,5", "160", "10%", "0", "Пропустить", "Без аванса")
        self.assertIn("Премия  200.00", result)
        self.assertIn("1892.00", result)

    def test_profile(self):
        self.visit("✏️ Настроить", "1800", "21", "2", "📅 По окладу")
        self.assertEqual(self.rows[0], ["Из профиля · 1800"])
        self.assertNotIn("1800", screen(self.db, 2, "/profile")[0])
        self.assertGreater(self.db.ttl("calcora:1:profile"), 0)
        result = self.visit("Из профиля · 1800", "Из профиля · 21", "Весь месяц", "20%",
                            "Без отпуска", "Без больничного", "Из профиля · 2", "Пропустить", "Без аванса")
        self.assertIn("Всего начислено  2160.00", result)

    def test_resume_legacy(self):
        self.db.set("calcora:1:draft", '{"salary":"1500"}')
        self.visit("🏠 Меню")
        self.assertIn(["▶️ Продолжить"], self.rows)
        self.assertIn("по графику", self.visit("▶️ Продолжить"))

    def test_reverse(self):
        self.assertIn("Всего начислено  2000.00", self.visit("🎯 Обратный", "1720", "0"))
        for children in (0, 1, 2, 15):
            for target in map(D, ("0", "0.01", "1100", "1150", "1153.01", "999999")):
                gross = gross_for(target, children)
                self.assertEqual(calculate(simple_data(gross, children))["На руки за месяц"], target)
        self.assertLessEqual(gross_for(D("1140"), 0), 1308)

    def test_history_length(self):
        for _ in range(5):
            self.visit("/calc", "2000", "20", "13", "200", "7", "35520", "2", "100", "9", "2", "Пропустить", "500")
        self.assertLess(len(render(self.visit("/history"))), 4096)

    def test_telegram(self):
        bot = Mock()
        msg = SimpleNamespace(chat=SimpleNamespace(id=1), from_user=SimpleNamespace(id=1), text="/start")
        respond(bot, self.db, msg)
        self.assertIn("По окладу", bot.send_message.call_args.kwargs["reply_markup"].to_dict()["keyboard"][0][0]["text"])
        self.visit("/quick", "2000", "0")
        msg.text = "📄 Скачать PDF"
        respond(bot, self.db, msg)
        self.assertTrue(bot.send_document.call_args.args[1].read().startswith(b"%PDF"))

    def test_select_pdf(self):
        self.visit("/quick", "2000", "0", "/quick", "3000", "0")
        self.assertIn("1720.00", self.visit("№2"))
        self.assertIn(["📄 PDF №2", "🗂 История"], self.rows)
        bot = Mock()
        msg = SimpleNamespace(chat=SimpleNamespace(id=1), from_user=SimpleNamespace(id=1), text="📄 PDF №2")
        with patch("main.receipt") as make:
            respond(bot, self.db, msg)
            self.assertIn("1720.00", make.call_args.args[0])
            self.assertNotIn("2580.00", make.call_args.args[0])
            bot.send_document.assert_called_once()
        self.db.delete("calcora:1:history")
        respond(bot, self.db, msg)
        bot.send_document.assert_called_once()
        self.assertIn("недоступна", bot.send_message.call_args.args[1])

    def test_history_during_input(self):
        question = self.visit("/quick", "1200", "0", "/hour", "12")
        self.visit("/history", "№1")
        self.assertIn(["▶️ Продолжить"], self.rows)
        self.assertEqual(question, self.visit("▶️ Продолжить"))


