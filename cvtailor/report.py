"""Informe de encaje en Markdown (siempre en español, es para el usuario)."""

from __future__ import annotations

from .models import FitReport, JobAnalysis, UsageSummary, ValidationReport

_STATUS = {"cumple": "CUMPLE", "parcial": "PARCIAL", "no_consta": "NO CONSTA"}
_SENIORITY = {"intern": "prácticas", "junior": "junior", "mid": "intermedio",
              "senior": "senior", "lead": "responsable de equipo", "unknown": "no consta"}
_WORK_MODE = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial",
              "unknown": "no consta"}


def render_report_md(
    analysis: JobAnalysis,
    report: FitReport,
    cv_validation: ValidationReport | None = None,
    letter_validation: ValidationReport | None = None,
    usage: UsageSummary | None = None,
    url: str = "",
) -> str:
    out: list[str] = []
    out.append(f"# Informe de encaje: {analysis.title} - {analysis.company}")
    out.append("")
    out.append(f"**Puntuación: {report.score} / 100**")
    out.append("")
    out.append(report.justification)
    if report.overall_comment:
        out.append("")
        out.append(report.overall_comment)

    out.append("")
    out.append("## Datos de la oferta")
    out.append("")
    out.append(f"- Puesto: {analysis.title}")
    out.append(f"- Empresa: {analysis.company}")
    out.append(f"- Idioma de la oferta: {'español' if analysis.language == 'es' else 'inglés'}")
    out.append(f"- Nivel: {_SENIORITY[analysis.seniority]}")
    out.append(f"- Modalidad: {_WORK_MODE[analysis.work_mode]}")
    out.append(f"- Ubicación: {analysis.location or 'no consta'}")
    if url:
        out.append(f"- URL de referencia: {url}")
    if analysis.keywords:
        out.append(f"- Palabras clave: {', '.join(analysis.keywords)}")
    for signal in analysis.signals:
        out.append(f"- Señal: {signal}")

    def section(title: str, statuses: tuple[str, ...]) -> None:
        items = [m for m in report.matches if m.status in statuses]
        out.append("")
        out.append(f"## {title} ({len(items)})")
        out.append("")
        if not items:
            out.append("Ninguno.")
            return
        for m in items:
            kind = "obligatorio" if m.kind == "must" else "deseable"
            out.append(f"- **[{_STATUS[m.status]}] {m.requirement}** ({kind})")
            if m.justification:
                out.append(f"  - Valoración: {m.justification}")
            for ev in m.evidence:
                out.append(f"  - Evidencia `{ev.id}`: {ev.text}")

    section("Requisitos que cumples", ("cumple",))
    section("Requisitos que cumples parcialmente", ("parcial",))
    section("Requisitos que no cumples o no constan en tu CV", ("no_consta",))

    out.append("")
    out.append("## Qué podrías reforzar")
    out.append("")
    if report.suggestions:
        out.extend(f"- {s}" for s in report.suggestions)
    else:
        out.append("Sin sugerencias.")

    if cv_validation is not None or letter_validation is not None:
        out.append("")
        out.append("## Control anti-invención")
        out.append("")
        for name, val in (("CV", cv_validation), ("Carta", letter_validation)):
            if val is None:
                continue
            out.append(f"- {name}: {len(val.errors)} error(es), {len(val.warnings)} aviso(s).")
            for issue in val.issues:
                where = f" (línea {issue.line_uid})" if issue.line_uid and issue.line_uid != "letter" else ""
                tag = "ERROR" if issue.severity == "error" else "Aviso"
                out.append(f"  - {tag}{where}: {issue.message}")

    if usage is not None and usage.calls:
        out.append("")
        out.append("## Uso del modelo")
        out.append("")
        out.append(f"- Proveedor y modelo: {usage.provider} / {usage.model}")
        out.append(f"- Llamadas: {usage.calls}")
        out.append(f"- Tokens: {usage.input_tokens} de entrada, {usage.output_tokens} de salida")
        if usage.provider == "anthropic":
            out.append(f"- Coste estimado: {usage.estimated_cost_usd:.4f} USD "
                       "(según los precios de config.yaml)")
    out.append("")
    return "\n".join(out)
