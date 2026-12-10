import os
import sys
import logging

import redis
import telebot
from telebot import types

from dialog import reply


def connect_bot():
    """Токен хранится в диспетчере учётных данных Windows."""
    import keyring
    from tkinter import Tk, simpledialog, messagebox
    from telebot.apihelper import ApiTelegramException

    provided = os.getenv("BOT_TOKEN")
    saved = provided or keyring.get_password("Calcora.Telegram", "bot")
    token = None if "--reset-token" in sys.argv else saved
    # Не выводим в журнал URL запросов с токеном.
    telebot.logger.setLevel(logging.CRITICAL)
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        while True:
            if not token:
                token = simpledialog.askstring(
                    "Calcora — подключение Telegram",
                    "Вставьте токен от @BotFather (Ctrl+V).\n"
                    "После проверки он сохранится в диспетчере\n"
                    "учётных данных Windows на этом компьютере.",
                    show="*", parent=root)
                if not token:
                    raise SystemExit("Подключение отменено.")
                token = token.strip()
            try:
                bot = telebot.TeleBot(token, threaded=False)
                account = bot.get_me()
            except (ValueError, ApiTelegramException) as error:
                if getattr(error, "error_code", 401) not in (401, 404):
                    raise SystemExit("Telegram временно недоступен. Повторите запуск.") from None
                messagebox.showerror("Calcora", "Telegram не принял токен. Скопируйте его целиком.", parent=root)
                token = None
                continue
            except Exception:
                raise SystemExit("Не удалось связаться с Telegram. Проверьте интернет.") from None
            if token != saved:
                keyring.set_password("Calcora.Telegram", "bot", token)
                messagebox.showinfo("Calcora", f"Подключён @{account.username}.\nНажмите OK и отправьте боту /start.", parent=root)
            print(f"Бот @{account.username} подключён.", flush=True)
            return bot
    finally:
        root.destroy()


def main():
    db = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
                              decode_responses=True, socket_connect_timeout=3, socket_timeout=3)
    try:
        db.ping()
    except redis.RedisError:
        raise SystemExit("Redis недоступен. Проверьте docker compose up -d и REDIS_URL.")
    bot = connect_bot()
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row("/calc", "/history").row("/back", "/cancel").row("/help", "/clear")

    @bot.message_handler(func=lambda msg: msg.chat.type == "private")
    def handle(message):
        try:
            answer = reply(db, message.from_user.id, message.text)
        except redis.RedisError:
            answer = "Нет связи с Redis. После восстановления проверьте /history."
        bot.send_message(message.chat.id, answer, reply_markup=keyboard)

    bot.infinity_polling(skip_pending=True)


if __name__ == "__main__":
    main()
