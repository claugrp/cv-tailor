"""Exportación a disco, con la última barrera anti-invención.

`export_documents` vuelve a validar el CV y la carta justo antes de escribir,
sin fiarse de ninguna validación anterior: entre la generación y la
exportación el usuario ha podido editar cualquier línea. Si queda un error sin
resolver se lanza ExportBlockedError y no se escribe ningún archivo.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from pathlib import Path

from .errors import ExportBlockedError
from .master import MasterIndex
from .models import FitReport, JobAnalysis, Letter, TailoredCV, UsageSummary
from .pdf import render_cv_pdf, render_letter_pdf
from .report import render_report_md
from .textutils import strip_accents
from .validator import (
    blocking_issues,
    letter_blocking_issues,
    validate_cv,
    validate_letter,
)

log = logging.getLogger(__name__)


def slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", strip_accents(text).lower()).strip("-")
    return slug[:max_len].strip("-") or "sin-nombre"


def export_documents(
    *,
    out_root: Path,
    index: MasterIndex,
    analysis: JobAnalysis,
    report: FitReport,
    cv: TailoredCV,
    letter: Letter,
    job_text: str,
    max_letter_words: int = 250,
    usage: UsageSummary | None = None,
    url: str = "",
    app_id: int | None = None,
    day: dt.date | None = None,
) -> dict[str, Path]:
    cv_validation = validate_cv(cv, index)
    letter_validation = validate_letter(letter, index, job_text, analysis.company, max_letter_words)

    blocking = blocking_issues(cv, cv_validation) + letter_blocking_issues(letter, letter_validation)
    if blocking:
        detail = "\n".join(
            f"- {'Carta' if i.line_uid == 'letter' else 'CV ' + str(i.line_uid)}: {i.message}"
            for i in blocking[:10]
        )
        raise ExportBlockedError(
            f"No se exporta: hay {len(blocking)} problema(s) de validación sin resolver. "
            "Corrige las líneas marcadas en rojo, restaura su texto original o acéptalas "
            "manualmente.",
            detail,
        )

    overridden = [ln.uid for ln in cv.lines if ln.manual_override and cv_validation.errors_for(ln.uid)]
    if overridden or (letter.manual_override and letter_validation.errors):
        log.warning(
            "Exportación con aceptación manual del usuario. Líneas del CV: %s. Carta: %s",
            overridden or "ninguna", bool(letter.manual_override and letter_validation.errors),
        )

    prefix = f"{app_id:04d}_" if app_id is not None else ""
    folder = out_root / f"{prefix}{slugify(analysis.company)}_{slugify(analysis.title)}"
    folder.mkdir(parents=True, exist_ok=True)
    name = slugify(index.master.contact.name).replace("-", "_")
    cv_name = "CV" if analysis.language == "es" else "Resume"
    letter_name = "Carta" if analysis.language == "es" else "Cover_Letter"

    paths = {
        "cv_pdf": render_cv_pdf(cv, folder / f"{cv_name}_{name}.pdf"),
        "letter_pdf": render_letter_pdf(letter, index.master.contact,
                                        folder / f"{letter_name}_{name}.pdf", day),
        "letter_txt": folder / f"{letter_name}_{name}.txt",
        "report_md": folder / "informe_encaje.md",
    }
    paths["letter_txt"].write_text(f"{letter.body}\n\n{letter.signature}\n", encoding="utf-8")
    paths["report_md"].write_text(
        render_report_md(analysis, report, cv_validation, letter_validation, usage, url),
        encoding="utf-8",
    )
    log.info("Documentos exportados en %s", folder)
    return paths
