"""The certificate as a PDF: the file a candidate downloads and the one the
"you passed" mail carries. One A4 landscape page in the brand's palette, in the
language the exam was taken in; the copy lives in notifications/locale.py.
"""
from __future__ import annotations

from datetime import datetime
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from backend.notifications.locale import render

PETROL = HexColor("#0C3A40")
TEAL = HexColor("#0F766E")
TEXT = HexColor("#16262A")
BODY = HexColor("#3A4D50")
MUTED = HexColor("#566A6D")
LINE = HexColor("#C2CFCC")


def _date(iso: str, lang: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.year}-{d.month:02d}-{d.day:02d}" if lang == "en" else f"{d.day:02d}/{d.month:02d}/{d.year}"


def _centered(c: canvas.Canvas, text: str, y: float, font: str, size: float, color, width: float) -> float:
    """Draw `text` centred, wrapped to `width`, its first line's TOP at `y`
    (the baseline sits a cap height below); return the y under the last line."""
    c.setFont(font, size)
    c.setFillColor(color)
    for line in simpleSplit(text, font, size, width):
        c.drawCentredString(c._pagesize[0] / 2, y - size * 0.8, line)
        y -= size * 1.3
    return y


def render_certificate_pdf(cert: dict, email: str, lang: str, verify_url: str) -> bytes:
    """`cert`: {code, full_name, issued_at (ISO), score, total}."""
    buf = BytesIO()
    page_w, page_h = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))
    c.setTitle(f"{render(lang, 'cert_pdf_title')} — {cert['full_name']}")
    c.setAuthor("StockAI")

    # Frame and the petrol band.
    c.setStrokeColor(LINE)
    c.setLineWidth(1)
    c.roundRect(24, 24, page_w - 48, page_h - 48, 14, stroke=1, fill=0)
    c.setStrokeColor(TEAL)
    c.setLineWidth(0.6)
    c.roundRect(34, 34, page_w - 68, page_h - 68, 10, stroke=1, fill=0)
    c.setFillColor(PETROL)
    c.rect(34, page_h - 104, page_w - 68, 70, stroke=0, fill=1)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(page_w / 2, page_h - 76, "StockAI")

    width = page_w - 200
    y = page_h - 150
    y = _centered(c, render(lang, "cert_pdf_title"), y, "Helvetica-Bold", 28, TEXT, width) - 30
    y = _centered(c, render(lang, "cert_pdf_intro"), y, "Helvetica", 14, MUTED, width) - 14
    y = _centered(c, cert["full_name"], y, "Helvetica-Bold", 34, TEAL, width) - 4
    if email:
        y = _centered(c, email, y, "Helvetica", 13, MUTED, width) - 26
    y = _centered(c, render(lang, "cert_pdf_body"), y, "Helvetica", 14, BODY, width - 120) - 30

    facts = "     ·     ".join([
        render(lang, "cert_pdf_score", score=cert["score"], total=cert["total"]),
        render(lang, "cert_pdf_issued", date=_date(cert["issued_at"], lang)),
        render(lang, "cert_pdf_code", code=cert["code"]),
    ])
    y = _centered(c, facts, y, "Helvetica-Bold", 13, TEXT, width) - 40
    shown_url = verify_url.split("://", 1)[-1]
    y = _centered(c, render(lang, "cert_pdf_verify", url=shown_url), y, "Helvetica", 11, MUTED, width)
    _centered(c, render(lang, "cert_pdf_note"), y, "Helvetica", 11, MUTED, width)
    c.linkURL(verify_url, (100, 40, page_w - 100, y + 30), relative=0)

    c.showPage()
    c.save()
    return buf.getvalue()
