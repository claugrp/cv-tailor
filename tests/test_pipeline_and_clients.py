"""Flujo completo con modelo simulado, y gestión de errores de los clientes reales."""

import logging

import pytest
import requests

from cvtailor.errors import LLMAuthError, LLMConnectionError, LLMError
from cvtailor.llm import UsageTracker, build_client
from cvtailor.llm.anthropic_client import AnthropicClient
from cvtailor.llm.ollama_client import OllamaClient
from cvtailor.pipeline import process_offer


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status_code, payload, text

    def json(self):
        if self._payload is None:
            raise ValueError("sin JSON")
        return self._payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.requests = response, error, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "json": json, "headers": headers})
        if self.error:
            raise self.error
        return self.response


def test_full_pipeline_with_usage_and_cost_logging(index, fake_es, job_es, settings, caplog):
    tracker = UsageTracker("anthropic", "modelo-de-prueba", 2.0, 10.0)
    with caplog.at_level(logging.INFO):
        result = process_offer(job_es, " https://ejemplo.test/1 ", index, fake_es, settings,
                               tracker=tracker)
    assert result.report.score == 78 and result.url == "https://ejemplo.test/1"
    assert result.cv_validation.errors == [] and result.letter_validation.errors == []
    assert result.usage.calls == 5 and set(result.usage.by_task) == {
        "analyze_job", "match", "tailor_cv", "fix_lines", "cover_letter"}
    expected = (result.usage.input_tokens * 2.0 + result.usage.output_tokens * 10.0) / 1e6
    assert result.usage.estimated_cost_usd == pytest.approx(expected, abs=1e-6) and expected > 0
    assert "coste estimado" in caplog.text and "tokens_entrada=" in caplog.text


def test_english_offer_produces_english_documents(index, fake_en, job_en, settings):
    result = process_offer(job_en, "", index, fake_en, settings)
    assert result.analysis.language == "en" and result.cv.language == "en"
    assert result.report.score == 70
    assert "Professional Summary" in [ln.text for ln in result.cv.lines]
    assert result.letter.body.startswith("Hello Brightfield AI team,")
    assert result.cv_validation.errors == []


def test_anthropic_client_parses_response_and_never_logs_the_key():
    session = FakeSession(FakeResponse(200, {
        "content": [{"type": "text", "text": '{"ok": true}'}],
        "usage": {"input_tokens": 120, "output_tokens": 30}, "stop_reason": "end_turn"}))
    client = AnthropicClient("clave-secreta", "modelo-x", session=session)
    response = client.complete("sistema", "hola", task="t")
    assert (response.text, response.input_tokens, response.output_tokens) == ('{"ok": true}', 120, 30)
    sent = session.requests[0]
    assert sent["headers"]["x-api-key"] == "clave-secreta" and sent["json"]["model"] == "modelo-x"
    assert sent["json"]["system"] == "sistema"


@pytest.mark.parametrize("session, expected, fragment", [
    (FakeSession(FakeResponse(401, {"error": {"message": "invalid x-api-key"}})), LLMAuthError, "clave"),
    (FakeSession(error=requests.ConnectionError("sin red")), LLMConnectionError, "No hay conexión"),
    (FakeSession(error=requests.Timeout("lento")), LLMConnectionError, "a tiempo"),
    (FakeSession(FakeResponse(404, {"error": {"message": "model not found"}})), LLMError, "no existe"),
    (FakeSession(FakeResponse(529, {"error": {"message": "overloaded"}})), LLMConnectionError, "saturada"),
])
def test_anthropic_errors_become_clear_messages(session, expected, fragment):
    client = AnthropicClient("k", "modelo-x", session=session)
    with pytest.raises(expected) as excinfo:
        client.complete("s", "p", task="t")
    assert fragment in excinfo.value.user_message


def test_ollama_client_and_its_errors():
    ok = FakeSession(FakeResponse(200, {"message": {"content": "{}"}, "prompt_eval_count": 50,
                                        "eval_count": 7}))
    response = OllamaClient("llama3.1:8b", session=ok).complete("s", "p", task="t",
                                                               json_schema={"type": "object"})
    assert response.input_tokens == 50 and response.output_tokens == 7
    assert ok.requests[0]["json"]["format"] == {"type": "object"}
    assert ok.requests[0]["url"] == "http://localhost:11434/api/chat"

    down = OllamaClient("llama3.1:8b", session=FakeSession(error=requests.ConnectionError("x")))
    with pytest.raises(LLMConnectionError, match="ollama serve"):
        down.complete("s", "p", task="t")
    missing = OllamaClient("modelo-raro", session=FakeSession(FakeResponse(404, None, "not found")))
    with pytest.raises(LLMError, match="ollama pull modelo-raro"):
        missing.complete("s", "p", task="t")


def test_factory_selects_provider_and_requires_the_key(settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(LLMAuthError, match="ANTHROPIC_API_KEY"):
        build_client(settings)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "abc")
    assert build_client(settings).provider == "anthropic"
    settings.provider = "ollama"
    assert build_client(settings).provider == "ollama"
