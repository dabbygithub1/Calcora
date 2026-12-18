"""Формирование расчётного листка в оперативной памяти."""
from io import BytesIO
from decimal import Decimal
from pathlib import Path
import os
import re
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor


def receipt(record):
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name, file in (("Regular", "arial.ttf"), ("Bold", "arialbd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    output = BytesIO()
    output.name = "Calcora.pdf"
    pdf = Canvas(output, pagesize=(595, 842))
    pdf.setTitle("Calcora — расчёт за месяц")
    navy, teal, grey = "#142D40", "#007669", "#465F6F"

    def label(x, y, value, size=12, color=navy, bold=False, right=False):
        pdf.setFillColor(HexColor(color))
        pdf.setFont("Bold" if bold else "Regular", size)
        (pdf.drawRightString if right else pdf.drawString)(x, y, value)

    stamp, title, *lines = record.splitlines()
    extra = [line for line in lines if line.startswith("Надбавка №")]
    appendix = len(lines) > 22 and bool(extra)
    if appendix:
        index = lines.index(extra[0])
        extra_total = sum(Decimal(line.rsplit("  ", 1)[1]) for line in extra)
        lines[index:index + len(extra)] = [f"Надбавки (подробно на стр. 2)  {extra_total:.2f}"]
    label(44, 781, "Calcora", 25, teal, True)
    label(551, 784, stamp, 11, grey, right=True)
    label(44, 718, "Расчёт заработной платы", 26, navy, True)
    label(44, 690, title.replace("Calcora · ", ""), 13, grey)
    y = 645
    step = min(36, 510 / len(lines))
    notes = []
    for line in lines:
        pair = re.fullmatch(r"(.+?)  (-?\d+\.\d+)", line)
        if not pair:
            if "/help" not in line:
                notes.append(line)
            continue
        key, value = pair.groups()
        total = key.startswith(("Остаток", "Аванс превышает"))
        strong = total or key in ("На руки за месяц", "Всего начислено")
        if total:
            pdf.setFillColor(HexColor("#DEF4ED"))
            pdf.roundRect(32, y-7, 531, step-1, 5, fill=1, stroke=0)
        label(44, y, key, 12, teal if total else navy, strong)
        label(551, y, value.replace(".", ","), 12, teal if total else navy, strong, True)
        pdf.setStrokeColor(HexColor("#DFE7EB"))
        if not total:
            pdf.line(44, y-7, 551, y-7)
        y -= step
    for note in notes:
        label(44, y-8, note, 11, grey)
        y -= 19
    label(44, 88, "Беларусь  /  2026", 11, teal, True)
    label(44, 64, "Учебная оценка за один месяц. Условия расчёта доступны в разделе «Помощь».", 10, grey)
    if appendix:
        pdf.showPage()
        label(44, 781, "Calcora", 25, teal, True)
        label(551, 784, stamp, 11, grey, right=True)
        label(44, 732, "Надбавки за месяц · BYN", 21, navy, True)
        for i, line in enumerate(extra):
            name, value = line.split("  ")
            label(44, 694 - i * 20, name)
            label(551, 694 - i * 20, value.replace(".", ","), right=True)
        label(44, 74, "Всего надбавок", 13, teal, True)
        label(551, 74, f"{extra_total:.2f}".replace(".", ","), 13, teal, True, True)
    pdf.save()
    output.seek(0)
    return output
