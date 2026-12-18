"""Validador anti-invención: cada test introduce una invención y exige que se detecte."""

import pytest

from cvtailor.models import Letter, Line
from cvtailor.validator import (
    blocking_issues,
    validate_cv,
    validate_letter,
    validate_line,
)
from conftest import EXAMPLE_ES, bullet, load_json


def codes(issues) -> set[str]:
    return {i.code for i in issues if i.severity == "error"}


# ------------------------------------------------------------ casos correctos


def test_clean_documents_pass_in_both_languages(cv_es, cv_en, index):
    for doc in (cv_es, cv_en):
        report = validate_cv(doc, index)
        assert report.errors == [], [i.message for i in report.errors]
        assert all(line.source_ids for line in doc.lines)


def test_number_formats_survive_translation(cv_en, index):
    # "10.400" (es) y "10,400" (en), "0,89" y "0.89", "100 %" y "100%".
    line = bullet(cv_en, "proj-greenmart-d1")
    assert "10,400" in line.text
    assert validate_line(line, "en", index) == []
    summary = bullet(cv_en, "sum-perfil")
    assert "five years" in summary.text  # "Cinco años" en el maestro
    assert validate_line(summary, "en", index) == []


# ------------------------------------------------- invenciones en logros/resumen


def test_detects_added_skill(cv_es, index):
    line = bullet(cv_es, "exp-nexeus-a1")
    line.text = "Limpieza y análisis exploratorio de datos estructurados con Docker y Kubernetes."
    issues = validate_line(line, "es", index)
    assert "termino_no_respaldado" in codes(issues)
    assert "Docker" in issues[0].message and "Kubernetes" in issues[0].message


def test_detects_real_skill_moved_to_a_job_where_it_was_not_used(cv_es, index):
    # PyTorch SÍ está en el CV maestro, pero no en este logro de las prácticas.
    line = bullet(cv_es, "exp-nexeus-a1")
    line.text = "Limpieza y análisis exploratorio de datos estructurados con PyTorch."
    assert "termino_no_respaldado" in codes(validate_line(line, "es", index))


def test_detects_invented_percentage(cv_es, index):
    line = bullet(cv_es, "exp-nexeus-a2")
    line.text = ("Diseño de dashboards interactivos con Looker Studio que redujeron un 30 % "
                 "el tiempo de elaboración de informes.")
    issues = validate_line(line, "es", index)
    assert "cifra_inventada" in codes(issues)
    assert "30" in issues[0].message


def test_detects_altered_figure(cv_es, index):
    line = bullet(cv_es, "proj-ecoenergy-d1")
    line.text = line.text.replace("0,89", "0,98")
    assert "cifra_inventada" in codes(validate_line(line, "es", index))


def test_detects_invented_team_size_written_in_words(cv_es, index):
    line = bullet(cv_es, "exp-semilleros-jefe-a3")
    line.text = "Liderazgo, formación y coordinación diaria de un equipo de doce personas."
    assert "cifra_inventada" in codes(validate_line(line, "es", index))


def test_detects_new_acronym_and_proper_noun(cv_es, index):
    line = bullet(cv_es, "exp-nexeus-a1")
    line.text = "Limpieza y transformación de datos estructurados en procesos ETL para Mercadona."
    issues = validate_line(line, "es", index)
    assert {"termino_no_respaldado", "nombre_nuevo"} <= codes(issues)
    assert any("Mercadona" in i.message for i in issues)


def test_detects_inflated_level(cv_es, index):
    line = bullet(cv_es, "sum-perfil")
    line.text = "Desarrollador Python experto en Ciencia de Datos, con amplia experiencia en análisis de datos."
    issues = validate_line(line, "es", index)
    assert "nivel_inflado" in codes(issues)


def test_detects_invented_month(cv_es, index):
    line = bullet(cv_es, "exp-nexeus-a3")
    line.text = "Redacción de documentación técnica y manuales de despliegue hasta diciembre."
    assert "fecha_inventada" in codes(validate_line(line, "es", index))


def test_first_model_response_of_the_spanish_example_is_caught(cv_es_raw, index):
    report = validate_cv(cv_es_raw, index)
    assert len(report.errors) == 1
    assert "API" in report.errors[0].message


def test_lexical_drift_is_only_a_warning(cv_es, index):
    line = bullet(cv_es, "exp-garden-segundo-a2")
    line.text = "Responsable máximo del establecimiento comercial cuando faltaba el gerente titular."
    issues = validate_line(line, "es", index)
    assert codes(issues) == set()
    assert any(i.code == "deriva_lexica" for i in issues)


# ------------------------------------------------------ datos fijos e identificadores


@pytest.mark.parametrize("role, source, tampered", [
    ("exp_meta", "exp-nexeus", "Empresa de Datos (ejemplo) | Ene – Dic 2026"),         # fechas
    ("exp_meta", "exp-nexeus", "Google | Jun – Ago 2026"),                   # empresa
    ("exp_title", "exp-nexeus", "Data Scientist"),                           # cargo
    ("edu_title", "edu-derecho", "Grado en Ingeniería Informática"),         # título
    ("skill_line", "skg-lenguajes", "Lenguajes: Python, JavaScript, Rust"),  # habilidad añadida
])
def test_fixed_data_cannot_be_modified(cv_es, index, role, source, tampered):
    line = next(ln for ln in cv_es.lines if ln.role == role and ln.source_ids[0] == source)
    line.text = tampered
    issues = validate_line(line, "es", index)
    assert codes(issues) == {"dato_fijo_modificado"}
    # Un dato fijo no admite aceptación manual: sigue bloqueando.
    line.manual_override = True
    assert blocking_issues(cv_es, validate_cv(cv_es, index))


def test_lines_without_or_with_unknown_ids_are_rejected(index):
    orphan = Line(uid="X1", role="bullet", mode="rewritten", text="Gestión de proyectos.", source_ids=[])
    ghost = Line(uid="X2", role="bullet", mode="rewritten", text="Gestión de proyectos.",
                 source_ids=["exp-inexistente-a1"], parent_id="exp-nexeus")
    assert codes(validate_line(orphan, "es", index)) == {"sin_identificador"}
    assert codes(validate_line(ghost, "es", index)) == {"id_inexistente"}


def test_achievement_cannot_be_shown_under_another_job(cv_es, index):
    line = bullet(cv_es, "exp-semilleros-jefe-a3")
    line.parent_id = "exp-nexeus"  # liderazgo "trasladado" a las prácticas de datos
    assert codes(validate_line(line, "es", index)) == {"logro_fuera_de_sitio"}


def test_manual_override_unblocks_only_rewritten_lines(cv_es, index):
    line = bullet(cv_es, "exp-nexeus-a1")
    line.text = "Limpieza de datos con Docker."
    report = validate_cv(cv_es, index)
    assert blocking_issues(cv_es, report)
    line.manual_override = True
    assert blocking_issues(cv_es, report) == []
    assert report.errors  # el error sigue registrado: no desaparece, solo deja de bloquear


# ----------------------------------------------------------------------- carta


def _letter(body: str, lang: str = "es") -> Letter:
    return Letter(language=lang, body=body, signature="Nombre Apellido (ejemplo)")


def test_example_letter_passes_with_a_warning_about_offer_terms(index, job_es):
    out = load_json(EXAMPLE_ES, "cover_letter")
    body = "\n\n".join([out["greeting"], *out["paragraphs"], out["closing"]])
    report = validate_letter(_letter(body), index, job_es, "Datalia Analytics")
    assert report.errors == []
    assert [i.code for i in report.warnings] == ["termino_solo_en_oferta"]


def test_letter_detects_inventions_length_and_template_phrases(index, job_es):
    body = ("Me dirijo a ustedes porque tengo 8 años de experiencia con Kubernetes y soy "
            "experto en Python. " + "palabra " * 250)
    report = validate_letter(_letter(body), index, job_es, "Datalia Analytics")
    found = {i.code for i in report.issues}
    assert {"carta_larga", "cifra_inventada", "termino_no_respaldado", "nivel_inflado",
            "frase_generica", "empresa_no_mencionada"} <= found
