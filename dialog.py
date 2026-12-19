"""Диалог общий для консоли и Telegram. В Redis храним ответы, а не сообщения."""
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D

from payroll import next_question, parse_value, report, simple_data, gross_for, wage_for, money, calculate

from guide import HOME, HELP, TOPICS, HINTS, explanation

BUTTONS = {
    "📄 PDF последнего": "/pdf",
    "📅 По окладу": "/calc", "⏱ По часам": "/hour", "⚡ Быстрый": "/quick",
    "🎯 Обратный": "/reverse", "👤 Профиль": "/profile", "🗂 История": "/history",
    "📖 Помощь": "/help", "🏠 Меню": "/start", "↩️ Назад": "/back",
    "✖️ Отменить": "/cancel", "📄 Скачать PDF": "/pdf", "✏️ Настроить": "/settings",
    "🗑 Удалить данные": "/clear", "✅ Да, удалить": "/confirm",
    "▶️ Продолжить": "/resume",
}
MENU = [["📅 По окладу", "⏱ По часам"], ["⚡ Быстрый", "🎯 Обратный"],
        ["🗂 История", "👤 Профиль"], ["📖 Помощь"]]
RESULT = [["🔎 Как посчитано?", "📄 Скачать PDF"], ["🗂 История", "🏠 Меню"]]
GUIDE = [["⚡ Быстрый", "💡 Что вводить?"], ["➕ Доплаты", "➖ Взносы"], ["🧾 Налог и вычеты", "🌿 Отпуск и болезнь"],
         ["🔒 Мои данные", "⚖️ Ограничения"], ["🏠 Меню"]]
MODES = {"calc": "📅 По окладу", "hour": "⏱ По часам", "quick": "⚡ Быстрый",
         "reverse": "🎯 Обратный", "settings": "👤 Настройка профиля"}
OPTIONS = {"norm": ["20", "21", "22", "23"], "worked": ["Весь месяц"],
           "count": ["0", "1", "2", "3", "4"],
           "hazard": ["Нет доплаты", "По часам вредности"],
           "union": ["Без профсоюза", "1%"],
           "saving": ["Нет договора", "1%", "3%", "5%"],
           "relief": ["Да, применяет", "Нет", "Не знаю"],
           "bonus": ["Без премии", "10%", "20%"], "leave": ["Без отпуска", "7", "14"],
           "sick": ["Без больничного", "3", "5"], "advance": ["Без аванса"],
           "children": ["0", "1", "2", "3"], "hours": ["160", "168", "176"]}
ZERO = {"bonus": "Без премии", "leave": "Без отпуска", "sick": "Без больничного",
        "advance": "Без аванса", "hazard": "Нет доплаты",
        "union": "Без профсоюза", "saving": "Нет договора"}
CHOICES = {"Пропустить": 0, "Только доплаты": 1, "Только взносы": 2, "Доплаты и взносы": 3}


def decode(raw):
    return {k: v if k == "_mode" else D(v) for k, v in json.loads(raw or "{}").items()}


def prompt(data, profile, error=""):
    field, question, _, high, _ = next_question(data)
    mode = data.get("_mode", "calc")
    step = len(data) + int("_mode" not in data)
    rows = []
    if field == "extras":
        rows.extend([["Только доплаты", "Только взносы"], ["Доплаты и взносы", "Пропустить"]])
    if field == "hazard" and data.get("count"):
        total = sum(v for k, v in data.items() if k.startswith("extra_"))
        question = f"Надбавки вместе — {total:.2f} BYN.\n\n" + question
    if field in profile and mode != "settings":
        rows.append([f"Из профиля · {profile[field]}"])
    options = [v for v in OPTIONS.get(field, []) if not v.isdigit() or int(v) <= high]
    if field == "hazard" and data.get("hours") == 0:
        options = ["Нет доплаты"]
    if options:
        rows.append(options)
    rows.extend([["❓ Подсказка", "↩️ Назад"], ["🏠 Меню", "✖️ Отменить"]])
    title = f"{MODES[mode]}  ·  Шаг {step}"
    return f"{title}\n\n{error}{question}", rows


def read_answer(text, data, profile):
    q = next_question(data)
    field = q[0]
    if field == "extras" and text in CHOICES:
        return D(CHOICES[text])
    if field == "relief" and text in OPTIONS["relief"]:
        return D(int(text == "Да, применяет"))
    if field == "hazard" and text == "По часам вредности" and data.get("hours") != 0:
        return D(-1)
    if field == "union" and text.endswith("%"):
        return -parse_value(text[:-1], (field, "", 0, 100, 2))
    if field == "saving" and text.endswith("%"):
        text = text[:-1]
    if field in profile and text == f"Из профиля · {profile[field]}":
        text = str(profile[field])
    if text == ZERO.get(field):
        text = "0"
    if field == "worked" and text == "Весь месяц":
        text = str(data["norm"])
    if field == "bonus" and text.endswith("%"):
        percent = parse_value(text[:-1], (field, "", 0, 1000, 2))
        return money(wage_for(data) * percent / 100)
    return parse_value(text, q)


def screen(db, uid, message):
    prefix = f"calcora:{uid}:"
    draft, history, prefs, confirm = (prefix + k for k in ("draft", "history", "profile", "confirm"))
    details = prefix + "details"
    text = message.strip()
    cmd = BUTTONS.get(text, text)
    profile = decode(db.get(prefs))
    saved = db.get(draft)
    menu = ([["▶️ Продолжить"]] if saved else []) + MENU
    if cmd == "/confirm":
        if db.getdel(confirm):
            db.delete(draft, history, prefs, details)
            return "Данные удалены из Redis.", MENU
        return "Запрос истёк. Для удаления откройте профиль.", menu
    db.delete(confirm)
    if cmd == "/clear":
        db.set(confirm, "1", ex=60)
        return ("Удалить профиль, историю и черновик из Redis?\nПодтверждение действует минуту.",
                [["✅ Да, удалить", "🏠 Меню"]])
    if cmd == "/start":
        return HOME, menu
    if cmd == "/help":
        return HELP, ([["▶️ Продолжить"]] if saved else []) + GUIDE
    if cmd in TOPICS:
        return TOPICS[cmd], ([["▶️ Продолжить"]] if saved else []) + [["📖 Помощь", "🏠 Меню"]]
    if cmd in ("🔎 Как посчитано?", "/explain"):
        detail = db.get(details)
        if detail:
            return detail, RESULT
        return "Разбор доступен для новых расчётов. Выберите режим ниже.", menu
    if cmd == "/profile":
        info = ("Оклад %s BYN\nРабочих дней по графику — %s\nДетей — %s" %
                (profile["salary"], profile["norm"], profile["children"]) if profile else "Профиль пока пуст.")
        return (f"👤 Мой профиль\n\n{info}\n\nСохранённые ответы появятся на кнопках. "
                "Можно вводить другие значения. Настройки хранятся 30 дней.",
                [["✏️ Настроить", "🗑 Удалить данные"], ["🏠 Меню"]])
    if cmd == "/cancel":
        db.delete(draft)
        return "Ввод отменён. Выберите расчёт.", MENU
    if cmd == "/history":
        records = db.lrange(history, 0, 4)
        if not records:
            return "История пуста.", menu
        return "\n\n──────────\n\n".join(records), [["📄 PDF последнего"], ["🏠 Меню"]]
    if cmd == "/pdf":
        return "Сначала завершите расчёт.", menu
    if cmd in {"/" + name for name in MODES}:
        data = {"_mode": cmd[1:]}
    elif not saved:
        return "Выберите расчёт ниже или начните с /calc.", MENU
    else:
        data = decode(saved)
        if cmd == "❓ Подсказка":
            field = next_question(data)[0]
            if field.startswith("extra_"):
                field = "extra"
            return prompt(data, profile, f"💡 {HINTS[field]}\n\n")
        if cmd == "/back":
            if not (data.keys() - {"_mode"}):
                db.delete(draft)
                return HOME, MENU
            data.popitem()
        elif cmd != "/resume":
            try:
                value = read_answer(text, data, profile)
            except ValueError as error:
                return prompt(data, profile, f"⚠️ {error}\n\n")
            field = next_question(data)[0]
            if field in ("union", "saving"):
                check = {"leave": 0, "sick": 0, "advance": 0, **data, field: value}
                if calculate(check)["На руки за месяц"] < 0:
                    return prompt(data, profile, "⚠️ Удержания превышают зарплату. Проверьте сумму или процент.\n\n")
            data[field] = value
    if next_question(data):
        db.set(draft, json.dumps(data, default=str), ex=1800)
        return prompt(data, profile)

    mode = data.pop("_mode", "calc")
    if mode == "settings":
        with db.pipeline() as tx:
            tx.set(prefs, json.dumps(data, default=str), ex=30 * 86400)
            tx.delete(draft)
            tx.execute()
        return "✅ Профиль сохранён на 30 дней.", MENU
    if mode in ("quick", "reverse"):
        amount = data["amount"]
        if mode == "reverse":
            amount = gross_for(amount, data["children"])
        data = simple_data(amount, data["children"])
    elif mode == "hour":
        data.update(leave=0, sick=0)
    result = report(dict(data, _mode=mode))
    stamp = datetime.now(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")
    with db.pipeline() as tx:
        tx.lpush(history, stamp + " · Минск\n" + result)
        tx.ltrim(history, 0, 4)
        tx.expire(history, 7 * 86400)
        tx.set(details, explanation(data), ex=7 * 86400)
        tx.delete(draft)
        tx.execute()
    return result, RESULT


def reply(db, uid, message):
    return screen(db, uid, message)[0]

