"""Формирование расчётного листка в оперативной памяти."""
from io import BytesIO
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
    label(44, 781, "Calcora", 25, teal, True)
    label(551, 784, stamp, 11, grey, right=True)
    label(44, 718, "Расчёт заработной платы", 26, navy, True)
    label(44, 690, title.replace("Calcora · ", ""), 13, grey)
    y = 635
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
            pdf.roundRect(32, y-11, 531, 34, 7, fill=1, stroke=0)
        label(44, y, key, 13, teal if total else navy, strong)
        label(551, y, value.replace(".", ","), 13, teal if total else navy, strong, True)
        pdf.setStrokeColor(HexColor("#DFE7EB"))
        if not total:
            pdf.line(44, y-12, 551, y-12)
        y -= 36
    for note in notes:
        label(44, y-8, note, 11, grey)
        y -= 19
    label(44, 88, "Беларусь  /  2026", 11, teal, True)
    label(44, 64, "Учебная оценка за один месяц. Условия расчёта доступны в разделе «Помощь».", 10, grey)
    pdf.save()
    output.seek(0)
    return output
