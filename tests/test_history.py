"""Historial en SQLite."""

import pytest

from cvtailor.errors import AppError
from cvtailor.history import STATUSES, HistoryStore
from cvtailor.matcher import build_report
from cvtailor.models import JobAnalysis, Letter, MatchOutput, UsageSummary
from conftest import EXAMPLE_ES, bullet, load_json


@pytest.fixture()
def record_args(index, cv_es, job_es):
    analysis = JobAnalysis.model_validate(load_json(EXAMPLE_ES, "analyze_job"))
    report = build_report(analysis, MatchOutput.model_validate(load_json(EXAMPLE_ES, "match")), index)
    letter = Letter(language="es", body="Hola, equipo.", signature="Nombre Apellido (ejemplo)")
    usage = UsageSummary(provider="anthropic", model="m", calls=4, input_tokens=9000,
                         output_tokens=2500, estimated_cost_usd=0.043)
    return dict(job_text=job_es, url="https://ejemplo.test/oferta/1", analysis=analysis,
                report=report, cv=cv_es, letter=letter, usage=usage)


def test_add_and_read_back(tmp_path, record_args):
    store = HistoryStore(tmp_path / "sub" / "h.sqlite3")
    app_id = store.add(**record_args)
    rec = store.get(app_id)
    assert rec.title == "Desarrollador/a Python Junior (Datos)" and rec.company == "Datalia Analytics"
    assert rec.status == "pendiente" and rec.fit_score == 78 and rec.notes == ""
    assert rec.url.endswith("/oferta/1") and rec.created_at[:2] == "20"
    assert rec.cv.lines[0].source_ids == ["contact"]  # la trazabilidad se conserva
    assert rec.usage.input_tokens == 9000 and rec.usage.estimated_cost_usd == 0.043
    # Los datos sobreviven a cerrar y volver a abrir la base de datos.
    assert HistoryStore(tmp_path / "sub" / "h.sqlite3").get(app_id).title == rec.title


def test_status_notes_filter_and_delete(tmp_path, record_args):
    store = HistoryStore(tmp_path / "h.sqlite3")
    first, second = store.add(**record_args), store.add(**record_args)
    for status in STATUSES:
        store.set_status(first, status)
        assert store.get(first).status == status
    store.set_notes(first, "Me llamó Marta de RR. HH. el lunes.")
    assert store.get(first).notes.startswith("Me llamó")
    assert [r.id for r in store.list_applications("oferta_recibida")] == [first]
    assert [r.id for r in store.list_applications("pendiente")] == [second]
    assert len(store.list_applications()) == 2
    store.delete(first)
    assert store.get(first) is None and len(store.list_applications()) == 1


def test_invalid_status_and_unknown_id(tmp_path, record_args):
    store = HistoryStore(tmp_path / "h.sqlite3")
    app_id = store.add(**record_args)
    with pytest.raises(AppError, match="Estado no válido"):
        store.set_status(app_id, "contratado")
    with pytest.raises(AppError, match="No existe"):
        store.set_notes(9999, "nada")


def test_edited_documents_are_saved(tmp_path, record_args, cv_es):
    store = HistoryStore(tmp_path / "h.sqlite3")
    app_id = store.add(**record_args)
    line = bullet(cv_es, "exp-nexeus-a3")
    line.text, line.manual_override = "Redacción de documentación técnica.", True
    letter = record_args["letter"].model_copy(update={"body": "Carta editada."})
    store.save_documents(app_id, cv_es, letter)
    store.set_export_dir(app_id, "/tmp/salidas/0001")
    rec = store.get(app_id)
    assert rec.letter.body == "Carta editada." and rec.export_dir == "/tmp/salidas/0001"
    assert rec.cv.line(line.uid).manual_override is True
