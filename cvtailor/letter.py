"""Carta de presentación: generación, validación y un reintento con motivos."""

from __future__ import annotations

import logging

from .config import GenerationSettings
from .llm import LLMClient, UsageTracker, generate_structured
from .master import MasterIndex
from .models import FitReport, JobAnalysis, Letter, LetterOutput, ValidationReport
from .prompts import render, system_prompt
from .validator import validate_letter

log = logging.getLogger(__name__)


def _to_letter(output: LetterOutput, lang: str, index: MasterIndex) -> Letter:
    paragraphs = [" ".join(p.split()) for p in output.paragraphs if p.strip()]
    body = "\n\n".join([output.greeting.strip(), *paragraphs, output.closing.strip()])
    return Letter(
        language=lang,  # type: ignore[arg-type]
        body=body,
        signature=index.master.contact.name,
        evidence_ids=output.evidence_ids,
    )


def write_letter(
    analysis: JobAnalysis,
    report: FitReport,
    job_text: str,
    index: MasterIndex,
    client: LLMClient,
    settings: GenerationSettings,
    tracker: UsageTracker | None = None,
) -> tuple[Letter, ValidationReport]:
    lang = analysis.language
    covered = [m for m in report.matches if m.status in ("cumple", "parcial")]
    missing = [m for m in report.matches if m.status == "no_consta"]
    feedback: list[str] = []
    letter: Letter | None = None
    validation = ValidationReport()

    # Un intento inicial más, como mucho, `regeneration_rounds` correcciones.
    for attempt in range(settings.regeneration_rounds + 1):
        output = generate_structured(
            client,
            task="cover_letter",
            system=system_prompt(),
            prompt=render(
                "letter",
                analysis=analysis,
                lang=lang,
                job_text=job_text.strip()[:6000],
                covered=covered,
                missing=missing,
                catalogue=index.to_prompt(lang),
                max_words=settings.letter_max_words,
                target_words=int(settings.letter_max_words * 0.8),
                feedback=feedback,
            ),
            model_cls=LetterOutput,
            retries=settings.json_retries,
            tracker=tracker,
        )
        letter = _to_letter(output, lang, index)
        validation = validate_letter(
            letter, index, job_text, analysis.company, settings.letter_max_words
        )
        if not validation.errors:
            break
        feedback = [i.message for i in validation.errors]
        log.info("Carta rechazada por el validador (intento %d): %s", attempt + 1, feedback)

    assert letter is not None
    return letter, validation
