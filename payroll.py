"""Учебный расчёт за один месяц 2026 года. Все суммы в BYN."""
from decimal import Decimal as D, ROUND_HALF_UP
import re

TAX = D("0.13")
PENSION = D("0.01")
LIMIT = D("1308")
PERSONAL = D("216")
AVG_DAYS = D("29.6")


def money(value):
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def questions(data):
    # Поле, вопрос, минимум, максимум, количество знаков после запятой.
    yield "salary", "Какой оклад за полный месяц до удержаний, BYN?", 0, 999999, 2
    yield "norm", "Сколько рабочих дней по графику за месяц?", 1, 31, 0
    yield "worked", "Сколько дней фактически отработано?", 0, int(data["norm"]), 0
    yield "bonus", "Сумма начисленной трудовой премии, BYN? Если нет, введите 0.", 0, 999999, 2
    yield "leave", "Сколько оплачиваемых календарных дней отпуска без праздников? Если нет, введите 0.", 0, 31-int(data["worked"]), 0
    if data["leave"]:
        yield "annual", "Учитываемый заработок за 12 полных месяцев перед отпуском, BYN?", 0, 9999999, 2
    remaining = 31 - int(data["worked"] + data["leave"])
    yield "sick", "Сколько оплачиваемых календарных дней болезни? Если нет, введите 0.", 0, remaining, 0
    if data["sick"]:
        yield "daily", "Среднедневной заработок по данным ФСЗН до применения процента, BYN?", 0, 999999, 6
        yield "years", "Сколько полных лет уплаты взносов в ФСЗН?", 0, 80, 0
    yield "children", "Сколько детей младше 18 лет с правом на вычет по общим правилам?", 0, 30, 0
    yield "advance", "Сколько уже выплачено авансом, BYN? Если ничего, введите 0.", 0, 999999, 2


def next_question(data):
    return next((q for q in questions(data) if q[0] not in data), None)


def parse_value(raw, question):
    _, _, low, high, places = question
    raw = raw.strip().replace(",", ".")
    pattern = r"[0-9]{1,8}" + (rf"(?:\.[0-9]{{1,{places}}})?" if places else "")
    if not re.fullmatch(pattern, raw) or not low <= D(raw) <= high:
        kind = f"Число до {places} знаков после запятой" if places else "Целое число"
        raise ValueError(f"{kind} в диапазоне от {low} до {high}.")
    return D(raw)


def calculate(d):
    wage = money(d["salary"] * d["worked"] / d["norm"])
    vacation = money(d.get("annual", D(0)) / 12 / AVG_DAYS * d["leave"])
    rate = D("1") if d.get("years", 0) >= 10 else D("0.8")
    benefit = money(d.get("daily", D(0)) * rate * d["sick"])
    insured = wage + vacation + d["bonus"]
    gross = insured + benefit
    personal = PERSONAL if gross <= LIMIT else D(0)
    family = d["children"] * (120 if d["children"] >= 2 else 63)
    base = max(D(0), gross - personal - family)
    tax = money(base * TAX)
    pension = money(insured * PENSION)
    net = gross - tax - pension
    return {
        "Оплата отработанных дней": wage, "Премия": d["bonus"],
        "Отпускные": vacation, "Больничный": benefit,
        "Всего начислено": gross, "Личный вычет по норме": personal,
        "Вычет на детей по норме": family, "База налога": base,
        "Подоходный налог (13%)": tax, "Взнос работника (1%)": pension,
        "На руки за месяц": net, "Аванс": d["advance"],
        "Остаток к выплате": net - d["advance"],
    }


def report(data):
    result = calculate(data)
    lines = ["Calcora · оценка за месяц · BYN"]
    for label, amount in result.items():
        if label == "Остаток к выплате" and amount < 0:
            label, amount = "Аванс превышает расчётную сумму на", -amount
        lines.append(f"{label}  {amount:.2f}")
    if data["sick"]:
        lines.append("Ставка пособия " + ("100%" if data["years"] >= 10 else "80%"))
    lines.append("Упрощённая модель 2026 года. Ограничения в /help.")
    return "\n".join(lines)
