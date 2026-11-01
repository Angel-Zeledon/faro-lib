"""Build the StockAI user manual as a PDF, one per language.

    cd Frontend && node scripts/export-docs.mjs          # help center -> docs/manual/content.json
    backend/.venv/Scripts/python.exe -m backend.scripts.build_manual

Writes `Frontend/public/stockai-manual-es.pdf` and `stockai-manual-en.pdf`, which the
landing page offers for download in whichever language the visitor is reading.

The CONTENT is not here, and since 2026-10-22 it is not a second copy either: it
is the help center itself (`Frontend/src/i18n/docs/`), exported to JSON. The
manual prints the getting-started and concept pages, the screen-by-screen
tutorials (every screen, every option, with the captures in
`Frontend/public/docs-img/<lang>/`), the assistant and integration pages, the
API walk-through and troubleshooting. One text, so the PDF and the site cannot
describe two different products. This file only lays it out.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

log = logging.getLogger("build_manual")

ROOT = Path(__file__).resolve().parents[2]
CONTENT_JSON = ROOT / "docs" / "manual" / "content.json"
PUBLIC_DIR = ROOT / "Frontend" / "public"
OUT_DIR = ROOT / "Frontend" / "public"

# Brand — the same Petróleo the product uses.
INK = colors.HexColor("#0C3A40")
ACCENT = colors.HexColor("#0E7C7B")
TEXT = colors.HexColor("#1B2325")
MUTED = colors.HexColor("#5C6B6E")
RULE = colors.HexColor("#DCE4E5")
TINT = colors.HexColor("#F2F7F7")
WARN_BG = colors.HexColor("#FFF7EC")
WARN_RULE = colors.HexColor("#E8A33D")

PAGE_W, PAGE_H = A4
MARGIN = 20 * mm
CONTENT_W = PAGE_W - 2 * MARGIN
MAX_IMAGE_H = 150 * mm

# The help-center sections the manual prints, in reading order. Since
# 2026-10-31 each screen is explained once, in the screen sections below (the
# older "daily use" and "analysis" pages were folded into them); "administracion"
# holds only the plan-limits page and novedades is a changelog, so neither is
# printed.
MANUAL_SECTIONS = [
    "primeros-pasos", "conceptos",
    "tutorial-compras", "tutorial-inventario", "tutorial-datos-y-analisis",
    "tutorial-administracion", "tutorial-acceso-y-portales",
    "asistente", "integraciones", "api-paso-a-paso", "solucion-de-problemas",
]

STRINGS = {
    "es": {
        "manual": "Manual de usuario",
        "subtitle": "Todo lo que hace StockAI, pantalla por pantalla, y su API.",
        "toc": "Contenido",
        "how_to_read": "Cómo leer este manual",
        "how_to_read_body": (
            "Es el mismo texto del centro de ayuda (stockai.es/docs), impreso. "
            "Empieza por cómo poner StockAI a andar y por las ideas que usa en "
            "todas partes; después recorre cada pantalla de principio a fin, con "
            "capturas reales, los pasos de cada tarea y el significado de cada "
            "opción; al final, la API paso a paso y la solución de problemas. "
            "Puedes leerlo seguido o abrirlo solo en la pantalla que tienes enfrente."
        ),
        "signals_title": "Las cuatro señales",
        "signals_body": (
            "Toda la aplicación gira alrededor de una sola cuenta: cuántos días "
            "aguantas con lo que tienes, comparado con lo que tarda tu proveedor "
            "en entregarte. De ahí salen cuatro señales, y las verás en casi "
            "todas las pantallas."
        ),
        "signals": [
            ("PEDIR_YA", "Te quedas sin producto antes de que llegue el próximo pedido."),
            ("PEDIR_PRONTO", "Todavía no es urgente, pero si esperas a la semana que viene ya lo será."),
            ("OK", "Tienes cobertura suficiente. No hay nada que decidir hoy."),
            ("SOBRESTOCK", "Tienes mucho más de lo que vas a vender: es dinero detenido."),
        ],
        "generated": "Generado el",
    },
    "en": {
        "manual": "User manual",
        "subtitle": "Everything StockAI does, screen by screen, and its API.",
        "toc": "Contents",
        "how_to_read": "How to read this manual",
        "how_to_read_body": (
            "This is the help center (stockai.es/en/docs), printed. It starts "
            "with getting StockAI running and the ideas it uses everywhere; then "
            "it walks every screen from start to end, with real captures, the "
            "steps of each task and what every option means; it ends with the "
            "API step by step and troubleshooting. Read it through, or open it "
            "only at the screen in front of you."
        ),
        "signals_title": "The four signals",
        "signals_body": (
            "The whole application turns on a single piece of arithmetic: how "
            "many days you last with what you hold, against how long your "
            "supplier takes to deliver. Four signals come out of it, and you "
            "will see them on almost every screen."
        ),
        "signals": [
            ("PEDIR_YA", "You run out before the next order arrives."),
            ("PEDIR_PRONTO", "Not urgent yet, but it will be if you wait until next week."),
            ("OK", "You have enough coverage. Nothing to decide today."),
            ("SOBRESTOCK", "You hold far more than you will sell: that is money standing still."),
        ],
        "generated": "Generated on",
    },
}

# Not in WinAnsi. Only used if DejaVu is unavailable and we fall back to Arial.
FALLBACK_SUBS = {"\u2192": "->", "\u2212": "-", "\u2265": ">=", "\u25b6": ">", "\u2605": "*",
                 "\u2264": "<=", "\u2248": "~"}

LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
CODE = re.compile(r"`([^`]+)`")


# ── Fonts ─────────────────────────────────────────────────────────────────────
def register_fonts() -> tuple[str, str, bool]:
    """Return (regular, bold, full_unicode).

    DejaVu covers the arrows, ≥ and ★ the content uses; Arial does not, and a
    missing glyph in reportlab is a silent black box, not an error. So when we
    fall back the caller substitutes those characters instead of shipping boxes.
    """
    try:
        import matplotlib

        ttf = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
        pdfmetrics.registerFont(TTFont("Manual", ttf / "DejaVuSans.ttf"))
        pdfmetrics.registerFont(TTFont("Manual-Bold", ttf / "DejaVuSans-Bold.ttf"))
        pdfmetrics.registerFont(TTFont("Manual-Mono", ttf / "DejaVuSansMono.ttf"))
        return "Manual", "Manual-Bold", True
    except Exception as exc:  # noqa: BLE001 - any failure means "use the fallback"
        log.warning("DejaVu unavailable (%s); falling back to Arial", exc)

    win = Path("C:/Windows/Fonts")
    if (win / "arial.ttf").exists():
        pdfmetrics.registerFont(TTFont("Manual", win / "arial.ttf"))
        pdfmetrics.registerFont(TTFont("Manual-Bold", win / "arialbd.ttf"))
        return "Manual", "Manual-Bold", False

    return "Helvetica", "Helvetica-Bold", False


# ── Content loading ───────────────────────────────────────────────────────────
def load_content() -> dict:
    """docs/manual/content.json, exported from the help center. Missing or
    lacking a section -> stop and say how to re-export, never print a gap."""
    if not CONTENT_JSON.exists():
        sys.exit("docs/manual/content.json is missing: run `cd Frontend && node scripts/export-docs.mjs`")
    data = json.loads(CONTENT_JSON.read_text(encoding="utf-8"))
    known = {s["slug"] for s in data["sections"]}
    missing = [s for s in MANUAL_SECTIONS if s not in known]
    if missing:
        sys.exit(f"Help-center sections missing from content.json: {missing}")
    return data


def chapters_for(content: dict, lang: str) -> list[dict]:
    by_slug = {s["slug"]: s for s in content["sections"]}
    out = []
    for slug in MANUAL_SECTIONS:
        meta = content["sectionTitles"][lang].get(slug, {"title": slug, "blurb": ""})
        pages = [content["pages"][lang][pid] for pid in by_slug[slug]["pages"]
                 if pid in content["pages"][lang]]
        # A tutorial page still being written is a stub ("TODO"): left out of
        # the PDF and named in the log, never printed as an empty chapter.
        stubs = [p["title"] for p in pages if p.get("description") == "TODO"]
        if stubs:
            log.warning("%s/%s: unwritten pages %s", lang, slug, stubs)
        out.append({"title": meta["title"], "intro": meta["blurb"],
                    "pages": [p for p in pages if p.get("description") != "TODO"]})
    return out


# ── Document ──────────────────────────────────────────────────────────────────
class Manual(BaseDocTemplate):
    """Two page templates: a bare cover, and the body with a running footer."""

    def __init__(self, path: str, lang: str, font: str, bold: str, **kw):
        super().__init__(path, pagesize=A4,
                         leftMargin=MARGIN, rightMargin=MARGIN,
                         topMargin=MARGIN, bottomMargin=MARGIN, **kw)
        self.lang = lang
        self.font = font
        self.bold = bold
        self.front_label = STRINGS[lang]["manual"]
        self.chapter = self.front_label
        frame = Frame(MARGIN, MARGIN, CONTENT_W, PAGE_H - 2 * MARGIN, id="body")
        self.addPageTemplates([
            PageTemplate(id="cover", frames=[frame]),
            # onPageEnd, not onPage: the running chapter name is set by
            # `afterFlowable`, which has not seen this page's heading yet
            # when onPage fires — the footer named the previous chapter on
            # every page a new one started.
            PageTemplate(id="body", frames=[frame], onPageEnd=self._footer),
        ])

    def beforeDocument(self):
        # multiBuild lays the story out twice; without this the second
        # pass starts with the last chapter of the first still set.
        self.chapter = self.front_label

    def afterFlowable(self, flowable):
        """Remember the current chapter for the footer, and feed the outline."""
        style = getattr(flowable, "style", None)
        name = getattr(style, "name", "")
        if name == "Chapter":
            self.chapter = flowable.getPlainText()
            self.notify("TOCEntry", (0, flowable.getPlainText(), self.page))
        elif name == "ScreenTitle":
            self.notify("TOCEntry", (1, flowable.getPlainText(), self.page))

    def _footer(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        canvas.line(MARGIN, MARGIN - 5 * mm, PAGE_W - MARGIN, MARGIN - 5 * mm)
        canvas.setFont(self.font, 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, MARGIN - 9.5 * mm, f"StockAI · {self.chapter}")
        canvas.drawRightString(PAGE_W - MARGIN, MARGIN - 9.5 * mm, str(doc.page))
        canvas.restoreState()


def styles(font: str, bold: str, mono: str) -> dict[str, ParagraphStyle]:
    base = dict(fontName=font, textColor=TEXT, alignment=TA_LEFT)
    return {
        "CoverTitle": ParagraphStyle("CoverTitle", fontName=bold, fontSize=34,
                                     leading=38, textColor=INK, spaceAfter=8),
        "CoverSub": ParagraphStyle("CoverSub", fontName=font, fontSize=13,
                                   leading=19, textColor=MUTED),
        "CoverMeta": ParagraphStyle("CoverMeta", fontName=font, fontSize=8.5,
                                    leading=13, textColor=MUTED),
        "Chapter": ParagraphStyle("Chapter", fontName=bold, fontSize=21,
                                  leading=25, textColor=INK, spaceAfter=6),
        # Same look, different name — front matter must stay out of the
        # table of contents, and `afterFlowable` recognises headings by name.
        "FrontH1": ParagraphStyle("FrontH1", fontName=bold, fontSize=21,
                                  leading=25, textColor=INK, spaceAfter=6),
        "FrontH2": ParagraphStyle("FrontH2", fontName=bold, fontSize=15,
                                  leading=19, textColor=INK, spaceBefore=4,
                                  spaceAfter=2),
        "Intro": ParagraphStyle("Intro", fontName=font, fontSize=10.5,
                                leading=16.5, textColor=MUTED,
                                spaceAfter=12, alignment=TA_LEFT),
        "ScreenTitle": ParagraphStyle("ScreenTitle", fontName=bold, fontSize=15,
                                      leading=19, textColor=INK, spaceBefore=4,
                                      spaceAfter=4),
        "H2": ParagraphStyle("H2", fontName=bold, fontSize=8.5, leading=12,
                             textColor=ACCENT, spaceBefore=12, spaceAfter=4),
        "H3": ParagraphStyle("H3", fontName=bold, fontSize=9.8, leading=14,
                             textColor=INK, spaceBefore=7, spaceAfter=2),
        "Body": ParagraphStyle("Body", fontSize=9.5, leading=15,
                               spaceAfter=4, **base),
        "Item": ParagraphStyle("Item", fontSize=9.5, leading=14.5,
                               leftIndent=13, spaceAfter=3.5, **base),
        "Cell": ParagraphStyle("Cell", fontSize=8.6, leading=12.6, **base),
        "CellKey": ParagraphStyle("CellKey", fontName=bold, fontSize=8.6,
                                  leading=12.6, textColor=INK),
        "Note": ParagraphStyle("Note", fontSize=8.8, leading=13.5, spaceAfter=2, **base),
        "Caption": ParagraphStyle("Caption", fontName=font, fontSize=8, leading=11.5,
                                  textColor=MUTED, spaceBefore=3),
        "Code": ParagraphStyle("Code", fontName=mono, fontSize=7.4, leading=10,
                               textColor=TEXT),
        "TocL0": ParagraphStyle("TocL0", fontName=bold, fontSize=10.5, leading=19,
                                textColor=INK, spaceBefore=9),
        "TocL1": ParagraphStyle("TocL1", fontName=font, fontSize=9.5, leading=15,
                                textColor=TEXT, leftIndent=13),
    }


def esc(text: str, full_unicode: bool) -> str:
    """Paragraph markup is XML, so the content's own <, > and & must be escaped."""
    if not full_unicode:
        for bad, good in FALLBACK_SUBS.items():
            text = text.replace(bad, good)
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inline(text: str, full_unicode: bool, mono: str) -> str:
    """The help center's inline markup (components/docs/inline.tsx) as
    reportlab markup: **bold**, `code`, and a link reduced to its label (a
    printed page cannot follow one)."""
    out = esc(text, full_unicode)
    out = LINK.sub(lambda m: m.group(1), out)
    out = BOLD.sub(lambda m: f"<b>{m.group(1)}</b>", out)
    out = CODE.sub(lambda m: f'<font face="{mono}">{m.group(1)}</font>', out)
    return out


PRINT_WIDTH_PX = 1200   # ~180 dpi across the 170 mm text column: sharp in print


def _print_copy(path: Path) -> Path:
    """A print-resolution JPEG of a capture, cached beside the build. The site's
    captures are 2x retina PNGs; embedded as they are, the manual weighed 38 MB."""
    from PIL import Image as PILImage

    cache = ROOT / "docs" / "manual" / ".print-cache"
    out = cache / f"{path.parent.name}-{path.stem}.jpg"
    if out.exists() and out.stat().st_mtime >= path.stat().st_mtime:
        return out
    cache.mkdir(parents=True, exist_ok=True)
    with PILImage.open(path) as im:
        im = im.convert("RGB")
        if im.width > PRINT_WIDTH_PX:
            im = im.resize((PRINT_WIDTH_PX, round(im.height * PRINT_WIDTH_PX / im.width)), PILImage.LANCZOS)
        im.save(out, "JPEG", quality=78, optimize=True, progressive=True)
    return out


def image(path: Path):
    """A capture scaled to the text column, capped in height so a tall
    full-page capture still fits a page."""
    if not path.exists():
        log.warning("missing image: %s", path.relative_to(ROOT))
        return None
    path = _print_copy(path)
    iw, ih = ImageReader(str(path)).getSize()
    w, h = CONTENT_W, CONTENT_W * ih / iw
    if h > MAX_IMAGE_H:
        w, h = w * MAX_IMAGE_H / h, MAX_IMAGE_H
    return Image(str(path), width=w, height=h)


def build(lang: str, content: dict, font: str, bold: str, uni: bool) -> Path:
    S = STRINGS[lang]
    mono = "Manual-Mono" if uni else "Courier"
    st = styles(font, bold, mono)
    out = OUT_DIR / f"stockai-manual-{lang}.pdf"
    doc = Manual(str(out), lang, font, bold,
                 title=f"StockAI — {S['manual']}", author="StockAI")

    def E(text: str) -> str:
        return esc(text, uni)

    def I(text: str) -> str:
        return inline(text, uni, mono)

    def grid(rows, widths, header=False):
        style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), TINT))
        return Table(rows, colWidths=widths, repeatRows=1 if header else 0, style=TableStyle(style))

    def boxed(flowables, bg, rule):
        return Table([[f] for f in flowables], colWidths=[CONTENT_W], style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("LINEBEFORE", (0, 0), (0, -1), 2, rule),
            ("LEFTPADDING", (0, 0), (-1, -1), 11),
            ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))

    def render(block: dict) -> list:
        t = block["t"]
        if t == "p":
            return [Paragraph(I(block["text"]), st["Body"])]
        if t == "h2":
            return [Paragraph(I(block["text"]).upper(), st["H2"])]
        if t == "h3":
            return [Paragraph(I(block["text"]), st["H3"])]
        if t == "ul":
            return [Paragraph(f"·  {I(it)}", st["Item"]) for it in block["items"]]
        if t == "steps":
            return [Paragraph(f"<b>{n}.</b>  {I(it)}", st["Item"]) for n, it in enumerate(block["items"], 1)]
        if t == "dl":
            return [grid([[Paragraph(I(k), st["CellKey"]), Paragraph(I(v), st["Cell"])] for k, v in block["items"]],
                         [52 * mm, CONTENT_W - 52 * mm]), Spacer(1, 6)]
        if t == "table":
            n = max(1, len(block["head"]))
            rows = [[Paragraph(I(c), st["CellKey"]) for c in block["head"]]]
            rows += [[Paragraph(I(c), st["Cell"]) for c in r] for r in block["rows"]]
            return [grid(rows, [CONTENT_W / n] * n, header=True), Spacer(1, 6)]
        if t == "note":
            warn = block.get("tone") == "warn"
            parts = []
            if block.get("title"):
                parts.append(Paragraph(f"<b>{I(block['title'])}</b>", st["Note"]))
            parts.append(Paragraph(I(block["text"]), st["Note"]))
            return [Spacer(1, 4), boxed(parts, WARN_BG if warn else TINT, WARN_RULE if warn else ACCENT),
                    Spacer(1, 6)]
        if t == "code":
            lines = [Paragraph(E(line).replace(" ", "&nbsp;") or "&nbsp;", st["Code"])
                     for line in block["text"].splitlines()]
            return [Spacer(1, 3), boxed(lines, TINT, RULE), Spacer(1, 6)]
        if t in ("shot", "img"):
            if t == "shot":
                path = PUBLIC_DIR / f"shot-{block['key']}{'-en' if lang == 'en' else ''}.png"
            else:
                path = PUBLIC_DIR / "docs-img" / lang / f"{block['src']}.png"
            img = image(path)
            if img is None:
                return []
            parts = [Spacer(1, 4), img]
            if block.get("caption"):
                parts.append(Paragraph(I(block["caption"]), st["Caption"]))
            return [KeepTogether(parts), Spacer(1, 6)]
        if t == "signals":
            return [grid([[Paragraph(I(i["label"]), st["CellKey"]), Paragraph(I(i["text"]), st["Cell"])]
                          for i in block["items"]], [38 * mm, CONTENT_W - 38 * mm]), Spacer(1, 6)]
        return []  # release notes: the manual is not a changelog

    story: list = []

    # ── Cover ────────────────────────────────────────────────────────────────
    story += [
        Spacer(1, 58 * mm),
        Paragraph("StockAI", st["CoverTitle"]),
        Paragraph(E(S["manual"]), ParagraphStyle(
            "CoverKicker", parent=st["CoverTitle"], fontSize=21, leading=25,
            textColor=ACCENT, spaceAfter=16)),
        Paragraph(E(S["subtitle"]), st["CoverSub"]),
        Spacer(1, 10 * mm),
        Table([[""]], colWidths=[46 * mm], rowHeights=[2.2],
              style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT)])),
        Spacer(1, 10 * mm),
        Paragraph(f"{E(S['generated'])} {_dt.date.today().isoformat()}", st["CoverMeta"]),
        NextPageTemplate("body"),
        PageBreak(),
    ]

    # ── How to read it, and the signals every screen leans on ────────────────
    story += [
        Paragraph(E(S["how_to_read"]), st["FrontH1"]),
        Paragraph(E(S["how_to_read_body"]), st["Body"]),
        Spacer(1, 6),
        Paragraph(E(S["signals_title"]), st["FrontH2"]),
        Paragraph(E(S["signals_body"]), st["Body"]),
        Spacer(1, 5),
        Table(
            [[Paragraph(E(sig), st["CellKey"]), Paragraph(E(desc), st["Cell"])]
             for sig, desc in S["signals"]],
            colWidths=[38 * mm, CONTENT_W - 38 * mm],
            style=TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), TINT),
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]),
        ),
        PageBreak(),
    ]

    # ── Table of contents ────────────────────────────────────────────────────
    from reportlab.platypus.tableofcontents import TableOfContents

    toc = TableOfContents()
    toc.levelStyles = [st["TocL0"], st["TocL1"]]
    story += [Paragraph(E(S["toc"]), st["FrontH1"]), Spacer(1, 4), toc, PageBreak()]

    # ── Chapters: one per help-center section, one entry per page ────────────
    for chapter in chapters_for(content, lang):
        if not chapter["pages"]:
            continue
        story += [
            Paragraph(E(chapter["title"]), st["Chapter"]),
            Paragraph(E(chapter["intro"]), st["Intro"]),
        ]
        for n, page in enumerate(chapter["pages"]):
            if n:
                story.append(PageBreak())
            story.append(Paragraph(E(page["title"]), st["ScreenTitle"]))
            story.append(Paragraph(I(page["description"]), st["Intro"]))
            for block in page["blocks"]:
                story += render(block)
        story.append(PageBreak())

    # multiBuild, twice over: the table of contents needs the page numbers that
    # only exist once the pages have been laid out.
    doc.multiBuild(story)
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    font, bold, uni = register_fonts()
    if not uni:
        log.warning("running without full Unicode: arrows and ≥ are substituted")
    content = load_content()
    for lang in ("es", "en"):
        out = build(lang, content, font, bold, uni)
        log.info("%s  (%.1f MB)", out, out.stat().st_size / 1e6)


if __name__ == "__main__":
    main()
