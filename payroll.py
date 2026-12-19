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


def extras(d):
    yield "extras", ("Что ещё есть в расчётном листке?\n\n"
                     "Доплаты — надбавки и работа во вредных условиях.\n"
                     "Взносы — профсоюз и добровольная пенсия.\n"
                     "Обязательный 1% в ФСЗН уже учтён."), 0, 3, 0
    if d["extras"] in (1, 3):
        yield "count", "Сколько отдельных надбавок за месяц? Без премии и доплаты за вредность. Введите от 0 до 30.", 0, 30, 0
        count = int(d["count"])
        for i in range(1, count + 1):
            yield f"extra_{i}", f"Надбавка №{i} из {count}. Сколько начислили за месяц до удержаний, BYN?", D("0.01"), 999999, 2
        yield "hazard", ("Сколько доплатили за вредные условия труда за месяц, BYN? "
                         "Можно ввести сумму или выбрать расчёт по часам."), 0, 999999, 2
        if d["hazard"] == -1:
            yield "hazard_rate", "Сколько доплачивают за один час во вредных условиях, BYN? Введите только доплату.", D("0.0001"), 9999, 4
            yield "hazard_hours", "Сколько часов вы работали именно во вредных условиях?", D("0.01"), d.get("hours", 744), 2
    if d["extras"] in (2, 3):
        yield "union", ("Удерживают ли у вас профсоюзный взнос? Введите сумму в BYN или ставку со знаком %, например 1%. "
                        "Процент считаю от начислений без больничного."), 0, 999999, 2
        yield "saving", ("Участвуете в программе дополнительной накопительной пенсии? "
                         "Введите свой процент по договору от 1 до 10. Если договора нет, выберите «Нет договора»."), 0, 10, 0
        if d["saving"]:
            yield "relief", "Бухгалтерия применяет налоговый вычет на ваш пенсионный взнос за этот месяц?", 0, 1, 0


def additions(d):
    items = {f"Надбавка №{i}": d[f"extra_{i}"] for i in range(1, int(d.get("count", 0)) + 1)}
    hazard = d.get("hazard", 0)
    if hazard == -1:
        hazard = money(d["hazard_rate"] * d["hazard_hours"])
    if hazard:
        items["Доплата за вредные условия"] = hazard
    return items


def questions(data):
    # Поле, вопрос, минимум, максимум, количество знаков после запятой.
    mode = data.get("_mode", "calc")
    children = ("children", "Сколько детей младше 18 лет с правом на вычет по общим правилам?", 0, 30, 0)
    if mode in ("quick", "reverse"):
        prompt = ("Какую сумму хотите получить на руки до выплаты аванса?" if mode == "reverse"
                  else "Сколько начислено до удержаний, включая премию? Без больничного.")
        yield "amount", prompt + " Введите сумму в BYN.", 0, 999999, 2
        yield children
        return
    if mode == "hour":
        yield "rate", "Сколько стоит час работы до удержаний, BYN?", 0, 9999, 2
        yield "hours", "Сколько часов отработано по обычной ставке?", 0, 744, 2
        yield "bonus", "Премия в BYN или процентах от оплаты часов (например, 15%).", 0, 999999, 2
        yield children
        yield from extras(data)
        yield "advance", "Сколько уже выплачено авансом, BYN?", 0, 999999, 2
        return
    yield "salary", "Какой оклад за полный месяц до удержаний, BYN?", 0, 999999, 2
    yield "norm", "Сколько рабочих дней по графику за месяц?", 1, 31, 0
    if mode == "settings":
        yield children
        return
    yield "worked", "Сколько дней фактически отработано?", 0, int(data["norm"]), 0
    yield "bonus", "Премия в BYN или процентах от оплаты отработанных дней (например, 15%).", 0, 999999, 2
    yield "leave", "Сколько оплачиваемых календарных дней отпуска без праздников? Если нет, введите 0.", 0, 31-int(data["worked"]), 0
    if data["leave"]:
        yield "annual", "Учитываемый заработок за 12 полных месяцев перед отпуском, BYN?", 0, 9999999, 2
    remaining = 31 - int(data["worked"] + data["leave"])
    yield "sick", "Сколько оплачиваемых календарных дней болезни? Если нет, введите 0.", 0, remaining, 0
    if data["sick"]:
        yield "daily", "Среднедневной заработок по данным ФСЗН до применения процента, BYN?", 0, 999999, 6
        yield "years", "Сколько полных лет уплаты взносов в ФСЗН?", 0, 80, 0
    yield children
    yield from extras(data)
    yield "advance", "Сколько уже выплачено авансом, BYN? Если ничего, введите 0.", 0, 999999, 2


def next_question(data):
    return next((q for q in questions(data) if q[0] not in data), None)


def parse_value(raw, question):
    _, _, low, high, places = question
    raw = raw.strip().replace(",", ".")
    if re.fullmatch(r"[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+(?:\.[0-9]+)?", raw):
        raw = "".join(raw.split())
    pattern = r"[0-9]{1,8}" + (rf"(?:\.[0-9]{{1,{places}}})?" if places else "")
    if not re.fullmatch(pattern, raw) or not low <= D(raw) <= high:
        kind = f"число (до {places} знаков после запятой)" if places else "целое число"
        raise ValueError(f"Введите {kind} в диапазоне от {low} до {high}.")
    return D(raw)


def wage_for(d):
    if "hours" in d:
        return money(d["rate"] * d["hours"])
    return money(d["salary"] * d["worked"] / d["norm"])


def calculate(d):
    wage = wage_for(d)
    vacation = money(d.get("annual", D(0)) / 12 / AVG_DAYS * d["leave"])
    rate = D("1") if d.get("years", 0) >= 10 else D("0.8")
    benefit = money(d.get("daily", D(0)) * rate * d["sick"])
    items = additions(d)
    insured = wage + vacation + d["bonus"] + sum(items.values())
    # Отрицательное значение кодирует выбор процента, положительное — сумму в BYN.
    union = d.get("union", D(0))
    if union < 0:
        union = money(-union * insured / 100)
    saving = money(insured * d.get("saving", 0) / 100)
    relief = saving if d.get("relief") else D(0)
    gross = insured + benefit
    personal = PERSONAL if gross <= LIMIT else D(0)
    family = d["children"] * (120 if d["children"] >= 2 else 63)
    base = max(D(0), gross - personal - family - relief)
    tax = money(base * TAX)
    pension = money(insured * PENSION)
    net = gross - tax - pension - union - saving
    return {
        "Оплата отработанных дней": wage, "Премия": d["bonus"], **items,
        "Отпускные": vacation, "Больничный": benefit,
        "Всего начислено": gross, "Личный вычет по норме": personal,
        "Вычет на детей по норме": family, "Вычет за накопительную пенсию": relief, "База налога": base,
        "Подоходный налог (13%)": tax, "Взнос работника (1%)": pension,
        "Профсоюзный взнос": union, "Накопительная пенсия": saving,
        "На руки за месяц": net, "Аванс": d["advance"],
        "Остаток к выплате": net - d["advance"],
    }


def simple_data(amount, children):
    return dict(salary=amount, norm=1, worked=1, children=children,
                bonus=D(0), leave=0, sick=0, advance=D(0))


def gross_for(target, children):
    # Три линейных участка. Проверяем соседние копейки из-за округления
    # двух удержаний и оба варианта на границе личного вычета.
    family = children * (120 if children >= 2 else 63)
    estimates = [target / (1 - PENSION)]
    for deduction in (family, family + PERSONAL):
        estimates.append((target - TAX * deduction) / (1 - PENSION - TAX))
    candidates = {money(x) + D(i) / 100 for x in estimates for i in range(-3, 4)}
    for amount in sorted(candidates):
        if amount >= 0 and calculate(simple_data(amount, children))["На руки за месяц"] == target:
            return amount
    raise ValueError("Не удалось подобрать начисление.")


def report(data):
    result = calculate(data)
    mode = data.get("_mode", "calc")
    titles = dict(calc="Оклад", hour="Почасовая оплата", reverse="Обратный расчёт", quick="Быстрый расчёт")
    lines = [f"Calcora · {titles[mode]} · BYN"]
    if mode == "hour":
        lines.append(f'{data["hours"]} ч × {data["rate"]} BYN')
    if mode == "reverse":
        lines.append("Минимальное начисление для заданной суммы")
    for label, amount in result.items():
        if label == "Взнос работника (1%)":
            label = "Пенсионный взнос в ФСЗН (1%)"
        if not amount and label in ("Вычет за накопительную пенсию", "Профсоюзный взнос", "Накопительная пенсия"):
            continue
        if label == "На руки за месяц" and not data["advance"]:
            continue
        if mode in ("quick", "reverse") and label == "Оплата отработанных дней":
            continue
        if mode == "hour" and label == "Оплата отработанных дней":
            label = "Оплата часов"
        if not amount and label in ("Премия", "Отпускные", "Больничный", "Аванс",
                                    "Личный вычет по норме", "Вычет на детей по норме"):
            continue
        if label == "Остаток к выплате" and amount < 0:
            label, amount = "Аванс превышает расчётную сумму на", -amount
        lines.append(f"{label}  {amount:.2f}")
    if data["sick"]:
        lines.append("Ставка пособия " + ("100%" if data["years"] >= 10 else "80%"))
    lines.append("Оценка за месяц · Беларусь · 2026 · /help")
    return "\n".join(lines)
