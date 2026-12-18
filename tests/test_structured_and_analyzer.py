"""Salidas estructuradas (JSON + reintento) y análisis de la oferta con modelo simulado."""

import pytest

from cvtailor.analyzer import analyze_job
from cvtailor.errors import JobTextError, LLMResponseError
from cvtailor.llm import FakeLLM, UsageTracker, generate_structured
from cvtailor.llm.structured import extract_json
from cvtailor.models import JobAnalysis
from conftest import EXAMPLE_ES, load_json


def test_extract_json_ignores_fences_and_chatter():
    text = 'Claro, aquí tienes:\n```json\n{"a": {"b": "llave } dentro"}}\n```\nEspero que sirva.'
    assert extract_json(text) == '{"a": {"b": "llave } dentro"}}'
    with pytest.raises(ValueError):
        extract_json('{"a": 1')


def test_invalid_json_is_retried_with_feedback():
    good = load_json(EXAMPLE_ES, "analyze_job")
    fake = FakeLLM({"analyze_job": ["esto no es JSON", {"title": ""}, good]})
    tracker = UsageTracker("simulado", "fake-1", 2.0, 10.0)
    result = generate_structured(fake, task="analyze_job", system="s", prompt="p",
                                 model_cls=JobAnalysis, retries=2, tracker=tracker)
    assert result.company == "Datalia Analytics"
    assert len(fake.calls) == 3 and tracker.calls == 3
    assert "NO era válida" in fake.calls[1]["prompt"]
    assert tracker.cost() > 0


def test_gives_up_after_the_allowed_retries():
    fake = FakeLLM({"analyze_job": ["nada", "nada", "nada"]})
    with pytest.raises(LLMResponseError):
        generate_structured(fake, task="analyze_job", system="s", prompt="p",
                            model_cls=JobAnalysis, retries=1)
    assert len(fake.calls) == 2


def test_analyze_job_extracts_structured_fields(fake_es, job_es, settings):
    analysis = analyze_job(job_es, fake_es, settings.generation)
    assert analysis.title == "Desarrollador/a Python Junior (Datos)"
    assert analysis.language == "es" and analysis.seniority == "junior"
    assert analysis.work_mode == "hybrid" and analysis.location == "Ciudad"
    assert len(analysis.must_have) == 5 and len(analysis.nice_to_have) == 5
    assert "Docker" in analysis.keywords
    assert job_es.strip()[:40] in fake_es.calls[0]["prompt"]


def test_language_is_cross_checked_and_lists_are_deduplicated(job_en, settings):
    payload = load_json(EXAMPLE_ES, "analyze_job") | {
        "language": "es",  # el modelo se equivoca: la oferta está en inglés
        "must_have": ["Good Python skills", "good python skills ", "Git"],
        "nice_to_have": ["Git", "Docker"],
    }
    analysis = analyze_job(job_en, FakeLLM({"analyze_job": [payload]}), settings.generation)
    assert analysis.language == "en"
    assert analysis.must_have == ["Good Python skills", "Git"]
    assert analysis.nice_to_have == ["Docker"]


@pytest.mark.parametrize("text", ["", "   \n ", "Buscamos programador Python junior en Ciudad."])
def test_empty_or_too_short_offer_is_rejected_before_calling_the_model(text, settings):
    fake = FakeLLM({})
    with pytest.raises(JobTextError):
        analyze_job(text, fake, settings.generation)
    assert fake.calls == []
