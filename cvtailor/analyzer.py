"""Análisis de la oferta: del texto pegado a un JobAnalysis estructurado."""

from __future__ import annotations

import logging

from .config import GenerationSettings
from .errors import JobTextError
from .llm import LLMClient, UsageTracker, generate_structured
from .models import JobAnalysis
from .prompts import render, system_prompt
from .textutils import detect_language, word_count

log = logging.getLogger(__name__)

MAX_JOB_CHARS = 20_000


def check_job_text(job_text: str, settings: GenerationSettings) -> str:
    """Valida la oferta ANTES de gastar una llamada al modelo."""
    text = (job_text or "").strip()
    if not text:
        raise JobTextError("Pega el texto de la oferta antes de analizarla.")
    words = word_count(text)
    if len(text) < settings.min_job_chars or words < settings.min_job_words:
        raise JobTextError(
            f"El texto es demasiado corto para ser una oferta completa ({words} palabras). "
            "Pega la descripción entera: funciones, requisitos y condiciones."
        )
    if len(text) > MAX_JOB_CHARS:
        log.warning("Oferta muy larga (%d caracteres): se recorta a %d.", len(text), MAX_JOB_CHARS)
        text = text[:MAX_JOB_CHARS]
    return text


def _clean(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = " ".join(item.split())
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def analyze_job(
    job_text: str,
    client: LLMClient,
    settings: GenerationSettings,
    tracker: UsageTracker | None = None,
) -> JobAnalysis:
    text = check_job_text(job_text, settings)
    analysis = generate_structured(
        client,
        task="analyze_job",
        system=system_prompt(),
        prompt=render("analyze_job", job_text=text),
        model_cls=JobAnalysis,
        retries=settings.json_retries,
        tracker=tracker,
    )
    # El idioma decide en qué lengua se genera todo lo demás, así que no se
    # deja solo en manos del modelo: se contrasta con un detector determinista.
    detected = detect_language(text)
    if detected != analysis.language:
        log.info("Idioma: el modelo dijo %s y el detector %s; se usa el detector.",
                 analysis.language, detected)
    must = _clean(analysis.must_have)
    nice = [n for n in _clean(analysis.nice_to_have) if n.lower() not in {m.lower() for m in must}]
    return analysis.model_copy(
        update={
            "language": detected,
            "title": " ".join(analysis.title.split()),
            "company": " ".join(analysis.company.split()) or "No consta",
            "must_have": must,
            "nice_to_have": nice,
            "keywords": _clean(analysis.keywords),
            "signals": _clean(analysis.signals),
        }
    )
