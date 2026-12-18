"""Informe de encaje: evidencias verificadas y puntuación determinista."""

from cvtailor.matcher import build_report, match_requirements
from cvtailor.models import JobAnalysis, MatchOutput
from conftest import EXAMPLE_ES, load_json


def _analysis() -> JobAnalysis:
    return JobAnalysis.model_validate(load_json(EXAMPLE_ES, "analyze_job"))


def test_score_follows_the_documented_formula(index, fake_es, settings):
    report = match_requirements(_analysis(), index, fake_es, settings.generation)
    # Obligatorios: 4 cumple + 1 parcial = 4,5/5 -> 0,9 * 70 = 63
    # Deseables:    2 cumple + 1 parcial = 2,5/5 -> 0,5 * 30 = 15
    assert report.score == 78
    assert "70%" in report.justification and "30%" in report.justification
    met = next(m for m in report.matches if m.requirement.startswith("Control de versiones"))
    assert [e.id for e in met.evidence] == ["sk-git", "sk-github"]
    assert all(e.text for e in met.evidence)


def test_claim_without_real_evidence_is_downgraded(index):
    output = MatchOutput.model_validate({"matches": [
        {"ref": "M1", "status": "cumple", "evidence_ids": ["sk-docker-inventado"],
         "justification": "Tiene Docker."},
        {"ref": "M2", "status": "cumple", "evidence_ids": [], "justification": "Seguro que sí."},
    ]})
    report = build_report(_analysis(), output, index)
    first, second = report.matches[0], report.matches[1]
    assert first.status == "no_consta" and first.downgraded and first.evidence == []
    assert second.status == "no_consta" and second.downgraded
    # Los requisitos que el modelo no evaluó cuentan como no acreditados.
    assert all(m.status == "no_consta" for m in report.matches)
    assert report.score == 0


def test_only_mandatory_requirements_take_full_weight(index):
    analysis = _analysis().model_copy(update={"nice_to_have": []})
    output = MatchOutput.model_validate({"matches": [
        {"ref": f"M{i}", "status": "cumple", "evidence_ids": ["sk-python"]} for i in range(1, 6)
    ]})
    assert build_report(analysis, output, index).score == 100
