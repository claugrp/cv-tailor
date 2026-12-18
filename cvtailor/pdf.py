"""Generación de PDF compatibles con ATS mediante ReportLab.

Por qué ReportLab y no HTML/CSS -> PDF (WeasyPrint, wkhtmltopdf...):

- Es Python puro: `pip install reportlab` y funciona igual en Windows, macOS y
  Linux. WeasyPrint necesita las bibliotecas nativas Pango/GTK, que en Windows
  son la causa más habitual de instalaciones fallidas.
- Un ATS no "ve" el PDF: extrae su capa de texto. Con ReportLab controlamos
  esa capa directamente: una sola columna, flujo de arriba abajo, sin tablas,
  sin imágenes, sin cajas flotantes, y solo fuentes estándar (Helvetica, una
  de las 14 fuentes base de PDF, que no hay que incrustar).
- El documento ya está estructurado como una lista de líneas con un rol; una
  plantilla HTML sería una capa intermedia sin beneficio.

El renderizador no decide contenido: recorre las líneas del documento en
orden y aplica a cada una el estilo de su rol.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from .models import Contact, Letter, TailoredCV

FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
DARK = colors.HexColor("#1a1a1a")
GREY = colors.HexColor("#444444")


def _style(name: str, **kw) -> ParagraphStyle:
    base = dict(fontName=FONT, fontSize=10, leading=13.5, textColor=DARK, alignment=TA_LEFT)
    base.update(kw)
    return ParagraphStyle(name, **base)


STYLES: dict[str, ParagraphStyle] = {
    "name": _style("name", fontName=FONT_BOLD, fontSize=18, leading=22),
    "headline": _style("headline", fontSize=11, leading=15, textColor=GREY),
    "contact_line": _style("contact_line", fontSize=9.5, leading=13, spaceAfter=2),
    "label": _style("label", fontName=FONT_BOLD, fontSize=11.5, leading=15,
                    spaceBefore=10, spaceAfter=1, keepWithNext=1),
    "summary": _style("summary", spaceBefore=3),
    "skill_line": _style("skill_line", spaceBefore=2),
    "exp_title": _style("exp_title", fontName=FONT_BOLD, fontSize=10.5, spaceBefore=6,
                        keepWithNext=1),
    "exp_meta": _style("exp_meta", textColor=GREY, keepWithNext=1),
    "bullet": _style("bullet", leftIndent=12, bulletIndent=2, spaceBefore=1.5),
    "proj_title": _style("proj_title", fontName=FONT_BOLD, fontSize=10.5, spaceBefore=6,
                         keepWithNext=1),
    "proj_tech": _style("proj_tech", fontSize=9.5, textColor=GREY, keepWithNext=1),
    "proj_url": _style("proj_url", fontSize=9, textColor=GREY, leftIndent=12),
    "edu_title": _style("edu_title", fontName=FONT_BOLD, spaceBefore=5, keepWithNext=1),
    "edu_meta": _style("edu_meta", textColor=GREY),
    "edu_detail": _style("edu_detail", fontSize=9.5, leading=13),
    "cert": _style("cert", spaceBefore=2),
    "language": _style("language", spaceBefore=2),
    "letter_body": _style("letter_body", fontSize=10.5, leading=15, spaceAfter=9),
}


def pdf_safe(text: str) -> str:
    """Deja el texto en el juego de caracteres de las fuentes estándar.

    Las fuentes base de PDF cubren Windows-1252 (tildes, ñ, ¿¡, guiones largos
    y comillas tipográficas incluidos). Cualquier otro carácter se sustituye
    por un equivalente simple para que no aparezca un recuadro negro.
    """
    replacements = {"→": "->", "✓": "-", "●": "•", "▪": "•", "‑": "-", " ": " ",
                    " ": " ", " ": " "}
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    text = text.encode("cp1252", errors="replace").decode("cp1252")
    return escape(text)


def _doc(path: Path, title: str, author: str) -> SimpleDocTemplate:
    path.parent.mkdir(parents=True, exist_ok=True)
    return SimpleDocTemplate(
        str(path), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
        title=title, author=author, subject=title,
    )


def render_cv_pdf(doc: TailoredCV, path: Path) -> Path:
    """Escribe el CV en `path`. No valida: de eso se ocupa export.py."""
    name = next((ln.text for ln in doc.lines if ln.role == "name"), "CV")
    story = []
    for line in doc.lines:
        style = STYLES.get(line.role, STYLES["summary"])
        text = pdf_safe(line.text)
        if line.role == "bullet":
            story.append(Paragraph(text, style, bulletText="•"))
        elif line.role == "label":
            story.append(Paragraph(text, style))
            story.append(HRFlowable(width="100%", thickness=0.6, color=GREY,
                                    spaceBefore=1, spaceAfter=3))
        elif line.role in ("skill_line", "language") and ": " in line.text:
            head, rest = line.text.split(": ", 1)
            story.append(Paragraph(f"<b>{pdf_safe(head)}:</b> {pdf_safe(rest)}", style))
        else:
            story.append(Paragraph(text, style))
    title = f"CV - {name}" if doc.language == "es" else f"Resume - {name}"
    _doc(path, title, name).build(story)
    return path


_MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
              "septiembre", "octubre", "noviembre", "diciembre"]
_MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]


def format_date(day: dt.date, lang: str) -> str:
    if lang == "es":
        return f"{day.day} de {_MONTHS_ES[day.month - 1]} de {day.year}"
    return f"{_MONTHS_EN[day.month - 1]} {day.day}, {day.year}"


def render_letter_pdf(
    letter: Letter, contact: Contact, path: Path, day: dt.date | None = None
) -> Path:
    day = day or dt.date.today()
    location, _ = contact.location.get(letter.language)
    parts = [location, contact.email, contact.phone, contact.linkedin, contact.github]
    story = [
        Paragraph(pdf_safe(contact.name), STYLES["name"]),
        Paragraph(pdf_safe(" | ".join(p for p in parts if p)), STYLES["contact_line"]),
        Spacer(1, 10 * mm),
        Paragraph(pdf_safe(format_date(day, letter.language)), STYLES["letter_body"]),
    ]
    for paragraph in letter.body.split("\n\n"):
        if paragraph.strip():
            story.append(Paragraph(pdf_safe(paragraph.strip()).replace("\n", "<br/>"),
                                   STYLES["letter_body"]))
    story.append(Paragraph(pdf_safe(letter.signature), STYLES["letter_body"]))
    title = "Carta de presentación" if letter.language == "es" else "Cover letter"
    _doc(path, f"{title} - {contact.name}", contact.name).build(story)
    return path
