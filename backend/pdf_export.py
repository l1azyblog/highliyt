"""Daftar va yozuvlarni PDF qilib eksport qilish (fpdf2, tashqi dasturlarsiz)."""
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

import library as lib
from i18n import t

FONT_DIR = Path(__file__).parent / "static" / "fonts"
REGULAR = FONT_DIR / "NotoSans-Regular.ttf"
BOLD = FONT_DIR / "NotoSans-Bold.ttf"

INK, MUTED, ACCENT, RULE = (17, 17, 20), (113, 113, 122), (59, 123, 255), (228, 228, 231)
KIND_LABELS = {"term": "Term or abbreviation", "formula": "Formula or unit", "passage": "Sentence or passage"}
# Shrift topilmasa: lotin-1 da yo'q belgilarni o'xshashiga almashtiramiz
_ASCII = str.maketrans({"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "“": '"', "”": '"',
                        "—": "-", "–": "-", "…": "...", "•": "-"})


class _PDF(FPDF):
    def __init__(self, footer_text: str):
        super().__init__(format="A4")
        self.footer_text = footer_text
        self.unicode = REGULAR.exists()
        if self.unicode:
            self.add_font("Noto", "", str(REGULAR))
            self.add_font("Noto", "B", str(BOLD if BOLD.exists() else REGULAR))
            self.base_family = "Noto"
        else:
            self.base_family = "helvetica"           # faqat lotin harflari to'g'ri chiqadi

    def clean(self, s: str) -> str:
        s = s or ""
        return s if self.unicode else s.translate(_ASCII).encode("latin-1", "replace").decode("latin-1")

    def footer(self):
        self.set_y(-14)
        self.set_font(self.base_family, "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, self.clean(f"{self.footer_text}  ·  {self.page_no()}"), align="C")

    def para(self, text, size=11, style="", color=INK, indent=0.0, gap=0.0):
        if not text:
            return
        self.set_font(self.base_family, style, size)
        self.set_text_color(*color)
        self.set_x(self.l_margin + indent)
        self.multi_cell(self.epw - indent, size * 0.5, self.clean(text), new_x="LMARGIN", new_y="NEXT")
        if gap:
            self.ln(gap)

    def rule(self):
        self.set_draw_color(*RULE)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())


def _item(pdf: _PDF, it: dict, _) -> None:
    if pdf.get_y() > pdf.h - 55:
        pdf.add_page()
    pdf.rule()
    pdf.ln(4)
    m = it["meaning"]

    pdf.para(it["title"], 13, "B", gap=0.5)
    meta = [_(KIND_LABELS.get(it["kind"], it["kind"]))] + [f"#{tag}" for tag in it["tags"]]
    pdf.para("  ·  ".join(meta), 9, color=MUTED, gap=2)

    if m["expansion"]:
        pdf.para(m["expansion"], 11, "B", gap=1)
    pdf.para(m["explanation"] or ("" if m["senses"] else m["short"]), 11, gap=1)
    for i, s in enumerate(m["senses"], 1):
        pos = f"{s['part_of_speech']} — " if s.get("part_of_speech") else ""
        pdf.para(f"{i}. {pos}{s['definition']}", 10, indent=4)

    if not it["context"] and it["text"] != it["title"]:
        pdf.para(it["text"], 10, color=MUTED, indent=5, gap=1)
    if it["context"]:
        pdf.ln(1)
        pdf.para(_("In context"), 9, "B", MUTED, gap=0.5)
        y0, page0 = pdf.get_y(), pdf.page_no()
        pdf.para(it["context"], 10, color=MUTED, indent=5)
        if pdf.page_no() == page0:                    # chap tomondagi ko'k chiziq
            pdf.set_draw_color(*ACCENT)
            pdf.set_line_width(0.6)
            pdf.line(pdf.l_margin + 1, y0, pdf.l_margin + 1, pdf.get_y())
            pdf.set_line_width(0.2)

    notes = [n["body"].strip() for n in it["notes"] if n["body"].strip()]
    if notes:
        pdf.ln(1)
        pdf.para(_("Own Notes"), 9, "B", MUTED, gap=0.5)
        for body in notes:
            pdf.para("• " + body.replace("**", ""), 10, indent=4, gap=0.5)

    url = it["source_url"] or ""
    if url.startswith(("http://", "https://")):
        pdf.set_font(pdf.base_family, "", 9)
        pdf.set_text_color(*ACCENT)
        pdf.cell(0, 6, pdf.clean(it["domain"] or url[:80]), link=url, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)


def build_pdf(user_id: int, lang: str, notebook_id: int | None = None) -> bytes | None:
    """Barcha daftarlar (yoki bitta daftar) PDF'i. Daftar topilmasa None qaytaradi."""
    def _(s, **kw):
        s = t(s, lang)
        return s.format(**kw) if kw else s

    notebooks = lib.export_tree(user_id, notebook_id)
    if notebook_id and not notebooks:
        return None
    user = lib.user_brief(user_id) or {"name": ""}

    pdf = _PDF(f"highliyt. · {user['name']}")
    pdf.set_title("highliyt. export")
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()

    pdf.para("highliyt.", 26, "B", gap=1)
    total = sum(len(nb["items"]) for nb in notebooks)
    pdf.para(_("{name} · exported {date} · {n} items", name=user["name"],
               date=datetime.now().strftime("%d.%m.%Y"), n=total), 10, color=MUTED, gap=6)

    for nb in notebooks:
        if pdf.get_y() > pdf.h - 70:
            pdf.add_page()
        pdf.ln(4)
        pdf.para(nb["name"], 18, "B", gap=1)
        pdf.para(_("{n} items", n=len(nb["items"])), 10, color=MUTED, gap=3)
        if not nb["items"]:
            pdf.para(_("This notebook is empty."), 11, color=MUTED)
        for it in nb["items"]:
            _item(pdf, it, _)
    return bytes(pdf.output())
