"""Диалог общий для консоли и Telegram. В Redis храним ответы, а не сообщения."""
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D

from payroll import next_question, parse_value, report, simple_data, gross_for, wage_for, money

HOME = """🧮 Calcora  ·  Зарплата в Беларуси

Сколько останется после удержаний? Выберите расчёт ниже.

📅 По окладу — дни работы, премия, отпуск и больничный.
⏱ По часам — ставка и отработанное время.
⚡ Быстрый — от начисленной суммы к сумме на руки.
🎯 Обратный — от желаемой суммы к начислению.

Оценка за один месяц 2026 года. Условия в разделе «Помощь»."""
HELP = """📖 Как пользоваться Calcora

Введите число или нажмите кнопку под сообщением. Дробную часть можно отделять запятой. Премию можно указать суммой или как 15% от оплаты за фактически отработанное время. Аванс вычитается после расчёта удержаний.

Оценка для основного места работы и обычной ставки 13%. Взнос работника 1% не берётся с больничного. Личный вычет 216 BYN действует при доходе до 1308 BYN включительно. На одного ребёнка применяется 63 BYN, на двух и более — по 120 BYN каждому.

В режиме оклада смены равны. Дни работы, отпуска и болезни не должны пересекаться. Проверьте дни по календарю месяца. Отпуск предполагает 12 полных месяцев без корректировок. Больничный — обычная болезнь работника без льгот. Остальные режимы предполагают обычный заработок без пособий. Минимумы, предельные базы, повышенные ставки и специальные вычеты не учитываются.

Используйте учебные данные. Черновик хранится 30 минут, до 5 итогов — 7 дней с последнего расчёта. Профиль хранится 30 дней с сохранения. Очистка Redis не удаляет переписку и PDF из Telegram."""

BUTTONS = {
    "📅 По окладу": "/calc", "⏱ По часам": "/hour", "⚡ Быстрый": "/quick",
    "🎯 Обратный": "/reverse", "👤 Профиль": "/profile", "🗂 История": "/history",
    "📖 Помощь": "/help", "🏠 Меню": "/start", "↩️ Назад": "/back",
    "✖️ Отменить": "/cancel", "📄 Скачать PDF": "/pdf", "✏️ Настроить": "/settings",
    "🗑 Удалить данные": "/clear", "✅ Да, удалить": "/confirm",
    "▶️ Продолжить": "/resume",
}
MENU = [["📅 По окладу", "⏱ По часам"], ["⚡ Быстрый", "🎯 Обратный"],
        ["🗂 История", "👤 Профиль"], ["📖 Помощь"]]
RESULT = [["📄 Скачать PDF", "🗂 История"], ["🏠 Меню", "📅 По окладу"]]
MODES = {"calc": "📅 По окладу", "hour": "⏱ По часам", "quick": "⚡ Быстрый",
         "reverse": "🎯 Обратный", "settings": "👤 Настройка профиля"}
OPTIONS = {"norm": ["20", "21", "22", "23"], "worked": ["Весь месяц"],
           "bonus": ["Без премии", "10%", "20%"], "leave": ["Без отпуска", "7", "14"],
           "sick": ["Без больничного", "3", "5"], "advance": ["Без аванса"],
           "children": ["0", "1", "2", "3"], "hours": ["160", "168", "176"]}
ZERO = {"bonus": "Без премии", "leave": "Без отпуска", "sick": "Без больничного",
        "advance": "Без аванса"}


def decode(raw):
    return {k: v if k == "_mode" else D(v) for k, v in json.loads(raw or "{}").items()}


def prompt(data, profile, error=""):
    field, question, _, high, _ = next_question(data)
    mode = data.get("_mode", "calc")
    step = len(data) + int("_mode" not in data)
    rows = []
    if field in profile and mode != "settings":
        rows.append([f"Из профиля · {profile[field]}"])
    options = [v for v in OPTIONS.get(field, []) if not v.isdigit() or int(v) <= high]
    if options:
        rows.append(options)
    rows.append(["↩️ Назад", "✖️ Отменить"])
    title = f"{MODES[mode]}  ·  Шаг {step}"
    return f"{title}\n\n{error}{question}", rows


def read_answer(text, data, profile):
    q = next_question(data)
    field = q[0]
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
    text = message.strip()
    cmd = BUTTONS.get(text, text)
    profile = decode(db.get(prefs))
    saved = db.get(draft)
    menu = ([["▶️ Продолжить"]] if saved else []) + MENU
    if cmd == "/confirm":
        if db.getdel(confirm):
            db.delete(draft, history, prefs)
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
        return HELP, menu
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
        return "\n\n──────────\n\n".join(records), [["📄 Скачать PDF"], ["🏠 Меню"]]
    if cmd == "/pdf":
        return "Сначала завершите расчёт.", menu
    if cmd in {"/" + name for name in MODES}:
        data = {"_mode": cmd[1:]}
    elif not saved:
        return "Выберите расчёт ниже или начните с /calc.", MENU
    else:
        data = decode(saved)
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
            data[next_question(data)[0]] = value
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
        tx.delete(draft)
        tx.execute()
    return result, RESULT


def reply(db, uid, message):
    return screen(db, uid, message)[0]
