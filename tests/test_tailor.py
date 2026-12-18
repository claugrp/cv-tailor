"""Ensamblado del CV y ciclo rechazo -> regeneración."""

from cvtailor.llm import FakeLLM
from cvtailor.models import JobAnalysis, TailorOutput
from cvtailor.tailor import assemble, restore_original, tailor_cv
from cvtailor.validator import validate_cv
from conftest import EXAMPLE_ES, bullet, load_json


def _analysis() -> JobAnalysis:
    return JobAnalysis.model_validate(load_json(EXAMPLE_ES, "analyze_job"))


def test_fixed_data_comes_from_the_master_not_from_the_model(cv_es, index):
    texts = [ln.text for ln in cv_es.lines]
    assert "Empresa de Datos (ejemplo) | Jun – Ago 2026" in texts
    assert "Empresa Logística (ejemplo) | 2022 – 2025" in texts
    assert texts[0] == "Nombre Apellido (ejemplo)"
    # Todos los puestos aparecen aunque el modelo no los hubiera citado.
    assert {"exp-nexeus", "exp-semilleros-jefe", "exp-garden-segundo"} <= {
        ln.source_ids[0] for ln in cv_es.lines if ln.role == "exp_title"}


def test_english_cv_uses_english_master_texts(cv_en):
    texts = [ln.text for ln in cv_en.lines]
    assert "Head of Dispatch" in texts and "Empresa de Datos (ejemplo) | Jun – Aug 2026" in texts
    assert "Languages: Python, JavaScript" in texts


def test_unknown_or_misplaced_ids_are_dropped_and_reported(index):
    payload = load_json(EXAMPLE_ES, "tailor_cv")
    payload["experience"][0]["bullets"].append(
        {"id": "exp-semilleros-jefe-a1", "text": "Planificación del almacén."})  # de otro puesto
    payload["projects"].append({"id": "proj-inventado", "bullets": []})
    payload["skills"][0]["skill_ids"].append("sk-rust")
    doc = assemble(TailorOutput.model_validate(payload), "es", index)
    notes = " ".join(doc.assembly_notes)
    assert "exp-semilleros-jefe-a1" in notes and "proj-inventado" in notes and "sk-rust" in notes
    assert "Rust" not in " ".join(ln.text for ln in doc.lines)
    # Las notas llegan al informe de validación como avisos: nada se descarta en silencio.
    assert len([i for i in validate_cv(doc, index).warnings if i.code == "nota_ensamblado"]) == 3


def test_rejected_line_is_regenerated(index, fake_es, settings):
    doc, report = tailor_cv(_analysis(), index, fake_es, settings.generation)
    assert [c["task"] for c in fake_es.calls] == ["tailor_cv", "fix_lines"]
    assert "API" in fake_es.calls[1]["prompt"]  # el motivo del rechazo viaja al modelo
    assert report.errors == []
    assert "con FastAPI y PostgreSQL" in bullet(doc, "proj-neocare-d1").text


def test_line_stays_flagged_when_regeneration_keeps_failing(index, settings):
    bad_fix = {"fixes": [{"uid": "L031", "text": "Aplicación web con API en FastAPI y Docker."}]}
    fake = FakeLLM({"tailor_cv": [load_json(EXAMPLE_ES, "tailor_cv")],
                    "fix_lines": [bad_fix, bad_fix]})
    doc, report = tailor_cv(_analysis(), index, fake, settings.generation)
    assert len(fake.calls) == 1 + settings.generation.regeneration_rounds
    assert report.errors_for("L031")  # no se exporta en silencio: queda marcada

    restore_original(doc.line("L031"))
    assert validate_cv(doc, index).errors == []
