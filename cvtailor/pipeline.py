"""Orquestación: una oferta entra, los tres documentos salen.

Este módulo no contiene lógica propia; encadena los pasos y es el único punto
que la interfaz necesita conocer. Mantenerlo sin dependencias de Flet permite
probar el flujo completo con un modelo simulado.
"""

from __future__ import annotations

import logging
from typing import Callable

from pydantic import BaseModel

from .analyzer import analyze_job
from .config import Settings
from .letter import write_letter
from .llm import LLMClient, UsageTracker, build_tracker
from .master import MasterIndex
from .matcher import match_requirements
from .models import (
    FitReport,
    JobAnalysis,
    Letter,
    TailoredCV,
    UsageSummary,
    ValidationReport,
)
from .tailor import tailor_cv

log = logging.getLogger(__name__)

ProgressCallback = Callable[[str], None]


class ProcessResult(BaseModel):
    job_text: str
    url: str = ""
    analysis: JobAnalysis
    report: FitReport
    cv: TailoredCV
    cv_validation: ValidationReport
    letter: Letter
    letter_validation: ValidationReport
    usage: UsageSummary


def process_offer(
    job_text: str,
    url: str,
    index: MasterIndex,
    client: LLMClient,
    settings: Settings,
    progress: ProgressCallback | None = None,
    tracker: UsageTracker | None = None,
) -> ProcessResult:
    notify = progress or (lambda message: None)
    gen = settings.generation
    tracker = tracker or build_tracker(settings, client)

    notify("1/4 Analizando la oferta...")
    analysis = analyze_job(job_text, client, gen, tracker)

    notify("2/4 Comparando los requisitos con tu CV maestro...")
    report = match_requirements(analysis, index, client, gen, tracker)

    notify("3/4 Adaptando el CV y validándolo línea a línea...")
    cv, cv_validation = tailor_cv(analysis, index, client, gen, tracker)

    notify("4/4 Redactando la carta de presentación...")
    letter, letter_validation = write_letter(analysis, report, job_text, index, client, gen, tracker)

    usage = tracker.summary()
    log.info(
        "Oferta procesada: %s - %s | encaje %d/100 | %d llamadas | %d tokens entrada, "
        "%d salida | coste estimado %.4f USD",
        analysis.title, analysis.company, report.score, usage.calls,
        usage.input_tokens, usage.output_tokens, usage.estimated_cost_usd,
    )
    return ProcessResult(
        job_text=job_text.strip(), url=url.strip(), analysis=analysis, report=report,
        cv=cv, cv_validation=cv_validation, letter=letter,
        letter_validation=letter_validation, usage=usage,
    )
