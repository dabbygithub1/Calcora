import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from payroll import next_question, parse_value, report

HELP = """Calcora · Беларусь · 2026
/calc — расчёт с начала
/back — исправить предыдущий ответ
/cancel — отменить ввод
/history — последние 5 результатов
/clear — удалить историю и черновик

Оценка для основного места работы, равных смен и обычной ставки 13%. Все выплаты относятся к одному месяцу. Дни работы, отпуска и болезни не должны пересекаться.
Отпуск предполагает 12 полных месяцев без корректировок. Больничный — обычная болезнь работника без льгот. Минимумы, предельные базы, повышенные ставки и специальные вычеты не учитываются.

Используйте учебные цифры. Сообщения проходят через Telegram. Redis хранит черновик 30 минут и до 5 итогов 7 дней с последнего расчёта. /clear не удаляет переписку в Telegram."""


def reply(db, uid, message):
    draft = f"calcora:{uid}:draft"
    history = f"calcora:{uid}:history"
    text = message.strip()
    if text in ("/start", "/help"):
        return HELP
    if text == "/clear":
        db.delete(draft, history)
        return "История и черновик удалены из Redis."
    if text == "/cancel":
        db.delete(draft)
        return "Ввод отменён. Новый расчёт — /calc."
    if text == "/history":
        return "\n\n".join(db.lrange(history, 0, 4)) or "История пуста."

    saved = db.get(draft)
    if text == "/calc":
        data = {}
    elif saved is None:
        return "Начните расчёт командой /calc. Условия и команды — /help."
    else:
        data = {k: Decimal(v) for k, v in json.loads(saved).items()}
        if text == "/back":
            if data:
                data.popitem()
        else:
            question = next_question(data)
            try:
                data[question[0]] = parse_value(text, question)
            except ValueError as error:
                return f"{error}\n{question[1]}"

    question = next_question(data)
    if question:
        db.set(draft, json.dumps(data, default=str), ex=1800)
        return question[1]

    result = report(data)
    stamp = datetime.now(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")
    with db.pipeline() as transaction:
        transaction.lpush(history, stamp + " · Минск\n" + result)
        transaction.ltrim(history, 0, 4)
        transaction.expire(history, 7 * 86400)
        transaction.delete(draft)
        transaction.execute()
    return result
