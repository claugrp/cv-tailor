"""Generación de PDF (formato ATS) y bloqueo de la exportación."""

import datetime as dt

import pytest
from pypdf import PdfReader

from cvtailor.errors import ExportBlockedError
from cvtailor.export import export_documents
from cvtailor.matcher import build_report
from cvtailor.models import JobAnalysis, Letter, MatchOutput
from cvtailor.pdf import render_cv_pdf
from conftest import EXAMPLE_ES, bullet, load_json


def _pdf_text(path) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(str(path)).pages)


def test_cv_pdf_is_ats_friendly(cv_es, tmp_path):
    path = render_cv_pdf(cv_es, tmp_path / "cv.pdf")
    reader = PdfReader(str(path))
    text = _pdf_text(path)
    # El texto se extrae completo, con tildes, y en el orden de lectura.
    assert "Nombre Apellido (ejemplo)" in text and "Ciudad, España" in text
    assert text.index("Perfil profesional") < text.index("Habilidades") < text.index("Formación")
    assert "10.400 filas y 11 columnas" in " ".join(text.split())
    assert len(reader.pages) <= 2
    for page in reader.pages:
        resources = page["/Resources"]
        assert "/XObject" not in resources  # sin imágenes
        fonts = {str(f.get_object()["/BaseFont"]) for f in resources["/Font"].values()}
        assert fonts <= {"/Helvetica", "/Helvetica-Bold"}  # solo fuentes estándar
    assert reader.metadata.author == "Nombre Apellido (ejemplo)"


def _export_args(index, cv, tmp_path, job_es, letter_body=None):
    analysis = JobAnalysis.model_validate(load_json(EXAMPLE_ES, "analyze_job"))
    report = build_report(analysis, MatchOutput.model_validate(load_json(EXAMPLE_ES, "match")), index)
    out = load_json(EXAMPLE_ES, "cover_letter")
    body = letter_body or "\n\n".join([out["greeting"], *out["paragraphs"], out["closing"]])
    letter = Letter(language="es", body=body, signature=index.master.contact.name)
    return dict(out_root=tmp_path / "salidas", index=index, analysis=analysis, report=report,
                cv=cv, letter=letter, job_text=job_es, app_id=7, day=dt.date(2026, 11, 16))


def test_export_writes_all_documents(cv_es, index, tmp_path, job_es):
    paths = export_documents(**_export_args(index, cv_es, tmp_path, job_es))
    assert paths["cv_pdf"].parent.name == "0007_datalia-analytics_desarrollador-a-python-junior-datos"
    assert all(p.exists() and p.stat().st_size > 0 for p in paths.values())
    letter_text = _pdf_text(paths["letter_pdf"])
    assert "16 de noviembre de 2026" in letter_text and "Datalia Analytics" in letter_text
    report_md = paths["report_md"].read_text(encoding="utf-8")
    assert "Puntuación: 78 / 100" in report_md and "`sk-git`" in report_md


def test_export_is_blocked_when_the_cv_contains_an_invention(cv_es, index, tmp_path, job_es):
    line = bullet(cv_es, "exp-nexeus-a1")
    line.text = "Limpieza de datos con Docker, reduciendo errores un 40 %."
    args = _export_args(index, cv_es, tmp_path, job_es)
    with pytest.raises(ExportBlockedError) as excinfo:
        export_documents(**args)
    assert line.uid in excinfo.value.detail
    assert not (tmp_path / "salidas").exists()  # no se ha escrito nada

    # Con aceptación manual explícita del usuario, sí se exporta.
    line.manual_override = True
    assert export_documents(**args)["cv_pdf"].exists()


def test_export_is_blocked_when_the_letter_is_invalid(cv_es, index, tmp_path, job_es):
    args = _export_args(index, cv_es, tmp_path, job_es,
                        letter_body="Hola, Datalia Analytics: tengo 9 años de experiencia con Kubernetes.")
    with pytest.raises(ExportBlockedError, match="sin resolver"):
        export_documents(**args)
