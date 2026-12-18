"""Informe de encaje entre la oferta y el CV maestro.

Reparto de responsabilidades (decisión de diseño):

- El MODELO hace lo que se le da bien: leer un requisito en lenguaje natural y
  señalar qué elementos del CV lo respaldan.
- El CÓDIGO hace lo que no se debe delegar: comprobar que esas evidencias
  existen y calcular la puntuación con una fórmula fija.

Una puntuación "a ojo" del modelo cambiaría de una ejecución a otra y tendería
a ser complaciente. Con la fórmula, la misma evaluación da siempre la misma
nota y la justificación es una cuenta que se puede repasar.
"""

from __future__ import annotations

import logging

from .config import GenerationSettings
from .llm import LLMClient, UsageTracker, generate_structured
from .master import MasterIndex
from .models import (
    EvidenceItem,
    FitReport,
    JobAnalysis,
    MatchOutput,
    ReportMatch,
)
from .prompts import render, system_prompt

log = logging.getLogger(__name__)

WEIGHT_MUST = 0.7
WEIGHT_NICE = 0.3
STATUS_VALUE = {"cumple": 1.0, "parcial": 0.5, "no_consta": 0.0}


def requirement_refs(analysis: JobAnalysis) -> list[tuple[str, str, str]]:
    """[(referencia, tipo, texto)]: M1.. para obligatorios, N1.. para deseables."""
    refs = [(f"M{i}", "must", text) for i, text in enumerate(analysis.must_have, 1)]
    refs += [(f"N{i}", "nice", text) for i, text in enumerate(analysis.nice_to_have, 1)]
    return refs


def build_report(
    analysis: JobAnalysis, output: MatchOutput, index: MasterIndex
) -> FitReport:
    """Convierte la salida del modelo en un informe verificado y puntuado."""
    by_ref = {m.ref.strip().upper(): m for m in output.matches}
    matches: list[ReportMatch] = []

    for ref, kind, text in requirement_refs(analysis):
        raw = by_ref.get(ref)
        if raw is None:
            # El modelo se saltó un requisito: se asume lo más prudente.
            matches.append(ReportMatch(
                requirement=text, kind=kind, status="no_consta",  # type: ignore[arg-type]
                justification="El modelo no evaluó este requisito; se considera no acreditado.",
                downgraded=True,
            ))
            continue
        valid_ids = list(dict.fromkeys(i for i in raw.evidence_ids if i in index.elements))
        status = raw.status
        justification = raw.justification.strip()
        downgraded = False
        if status != "no_consta" and not valid_ids:
            # Anti-invención aplicada al informe: decir "cumple" sin señalar
            # una evidencia real del CV no vale.
            status = "no_consta"
            downgraded = True
            justification = (
                "Rebajado automáticamente: el modelo lo dio por cumplido sin citar "
                "ninguna evidencia existente en el CV maestro."
            )
        if status == "no_consta":
            valid_ids = []
        matches.append(ReportMatch(
            requirement=text,
            kind=kind,  # type: ignore[arg-type]
            status=status,
            evidence=[EvidenceItem(id=i, text=index.evidence_text(i, "es")) for i in valid_ids],
            justification=justification,
            downgraded=downgraded,
        ))

    score, justification = compute_score(matches)
    return FitReport(
        score=score,
        justification=justification,
        matches=matches,
        suggestions=[s.strip() for s in output.suggestions if s.strip()],
        overall_comment=output.overall_comment.strip(),
    )


def compute_score(matches: list[ReportMatch]) -> tuple[int, str]:
    """Puntuación 0-100: 70 % requisitos obligatorios, 30 % deseables.

    Cada requisito vale 1 (cumple), 0,5 (parcial) o 0 (no consta). Si la
    oferta solo tiene un tipo de requisito, ese tipo vale el 100 %.
    """
    must = [m for m in matches if m.kind == "must"]
    nice = [m for m in matches if m.kind == "nice"]
    if not must and not nice:
        return 0, "La oferta no contiene requisitos identificables; no se puede puntuar."

    def ratio(items: list[ReportMatch]) -> float:
        return sum(STATUS_VALUE[m.status] for m in items) / len(items)

    def describe(items: list[ReportMatch]) -> str:
        ok = sum(1 for m in items if m.status == "cumple")
        partial = sum(1 for m in items if m.status == "parcial")
        missing = len(items) - ok - partial
        return f"{ok} cumplidos, {partial} parciales y {missing} sin acreditar de {len(items)}"

    if must and nice:
        w_must, w_nice = WEIGHT_MUST, WEIGHT_NICE
    elif must:
        w_must, w_nice = 1.0, 0.0
    else:
        w_must, w_nice = 0.0, 1.0

    value = 0.0
    parts = []
    if must:
        value += w_must * ratio(must)
        parts.append(f"Obligatorios ({w_must:.0%} de la nota): {describe(must)} "
                     f"-> {ratio(must):.0%}.")
    if nice:
        value += w_nice * ratio(nice)
        parts.append(f"Deseables ({w_nice:.0%} de la nota): {describe(nice)} "
                     f"-> {ratio(nice):.0%}.")
    score = round(value * 100)
    parts.append("Cada requisito cuenta 1 si se cumple, 0,5 si es parcial y 0 si no consta.")
    return score, " ".join(parts)


def match_requirements(
    analysis: JobAnalysis,
    index: MasterIndex,
    client: LLMClient,
    settings: GenerationSettings,
    tracker: UsageTracker | None = None,
) -> FitReport:
    refs = requirement_refs(analysis)
    if not refs:
        return build_report(analysis, MatchOutput(matches=[]), index)
    output = generate_structured(
        client,
        task="match",
        system=system_prompt(),
        prompt=render("match", analysis=analysis, requirements=refs,
                      catalogue=index.to_prompt("es")),
        model_cls=MatchOutput,
        retries=settings.json_retries,
        tracker=tracker,
    )
    return build_report(analysis, output, index)
