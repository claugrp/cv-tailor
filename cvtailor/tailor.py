"""Generación del CV adaptado: selección del modelo -> documento trazable.

Flujo:

    TailorOutput (JSON del modelo: ids + textos reformulados)
        |  assemble()          el código construye las líneas; los datos fijos
        v                      se copian del maestro, nunca del modelo
    TailoredCV (líneas con source_ids)
        |  validate_cv()       comprobaciones deterministas
        v
    ¿errores en líneas reformuladas?
        |  regenerate()        se devuelven al modelo con el motivo, N rondas
        v
    TailoredCV final + ValidationReport (lo que siga mal se muestra en rojo)
"""

from __future__ import annotations

import logging

from .config import GenerationSettings
from .i18n import label_id
from .llm import LLMClient, UsageTracker, generate_structured
from .master import CONTACT_ID, MasterIndex
from .models import (
    BlockSelection,
    FixOutput,
    JobAnalysis,
    Line,
    TailoredCV,
    TailorOutput,
    ValidationReport,
)
from .prompts import render, system_prompt
from .validator import fixed_text, validate_cv

log = logging.getLogger(__name__)


class _Builder:
    """Acumula líneas asignando identificadores internos correlativos."""

    def __init__(self, lang: str, index: MasterIndex) -> None:
        self.lang = lang
        self.index = index
        self.lines: list[Line] = []
        self.notes: list[str] = []

    def _uid(self) -> str:
        return f"L{len(self.lines) + 1:03d}"

    def fixed(self, role: str, source_ids: list[str], parent_id: str | None = None) -> None:
        text, fallback = fixed_text(role, source_ids, self.lang, self.index)
        if not text:
            return
        if fallback:
            self.notes.append(
                f"«{text}» no tiene versión en el idioma de la oferta en el CV maestro "
                "y se muestra en el otro idioma."
            )
        mode = "label" if role == "label" else "fixed"
        self.lines.append(Line(uid=self._uid(), role=role, mode=mode, text=text,
                               source_ids=source_ids, parent_id=parent_id, original_text=text))

    def label(self, key: str) -> None:
        self.fixed("label", [label_id(key)])

    def rewritten(self, role: str, source_ids: list[str], text: str,
                  parent_id: str | None = None) -> None:
        primary = source_ids[0] if source_ids else ""
        original, fallback = self.index.text(primary, self.lang) if primary else ("", False)
        self.lines.append(Line(
            uid=self._uid(), role=role, mode="rewritten", text=" ".join(text.split()),
            source_ids=source_ids, parent_id=parent_id,
            original_text=original, translated=fallback,
        ))


def assemble(output: TailorOutput, lang: str, index: MasterIndex) -> TailoredCV:
    """Construye el CV línea a línea a partir de la selección del modelo.

    Orden de secciones (fijo, pensado para un perfil junior en transición):
    resumen, habilidades, experiencia técnica, proyectos, experiencia de
    gestión, formación, certificaciones, idiomas.
    """
    m = index.master
    b = _Builder(lang, index)

    # --- Cabecera ---
    b.fixed("name", [CONTACT_ID])
    b.fixed("headline", [CONTACT_ID])
    b.fixed("contact_line", [CONTACT_ID])

    # --- Resumen ---
    b.label("summary")
    summary_ids = list(dict.fromkeys(output.summary.source_ids))
    if m.summary.id in summary_ids:
        summary_ids.remove(m.summary.id)
    summary_ids.insert(0, m.summary.id)  # el resumen maestro siempre es el origen principal
    b.rewritten("summary", summary_ids, output.summary.text)

    # --- Habilidades ---
    groups_by_id = {g.id: g for g in m.skill_groups}
    skill_lines: list[list[str]] = []
    used_groups: set[str] = set()
    for sel in output.skills:
        group = groups_by_id.get(sel.group_id)
        if group is None:
            b.notes.append(f"El modelo citó un grupo de habilidades inexistente: {sel.group_id}.")
            continue
        if group.id in used_groups:
            continue
        valid = {s.id for s in group.items}
        chosen = list(dict.fromkeys(i for i in sel.skill_ids if i in valid))
        dropped = [i for i in sel.skill_ids if i not in valid]
        if dropped:
            b.notes.append(
                f"Se descartaron habilidades que no existen en «{group.id}»: {', '.join(dropped)}."
            )
        if chosen:
            used_groups.add(group.id)
            skill_lines.append([group.id, *chosen])
    if skill_lines:
        b.label("skills")
        for ids in skill_lines:
            b.fixed("skill_line", ids)

    # --- Experiencia: todos los puestos, en el orden del maestro ---
    selected = {blk.id: blk for blk in output.experience}
    for blk in output.experience:
        if blk.id not in {e.id for e in m.experience}:
            b.notes.append(f"El modelo citó un puesto inexistente: {blk.id}.")

    def experience_section(category: str, label_key: str) -> None:
        jobs = [e for e in m.experience if e.category == category]
        if not jobs:
            return
        b.label(label_key)
        for exp in jobs:
            b.fixed("exp_title", [exp.id])
            b.fixed("exp_meta", [exp.id])
            _bullets(b, selected.get(exp.id), exp.id, {a.id for a in exp.achievements})

    experience_section("tech", "experience_tech")

    # --- Proyectos ---
    projects_by_id = {p.id: p for p in m.projects}
    project_blocks = []
    seen_projects: set[str] = set()
    for blk in output.projects:
        if blk.id not in projects_by_id:
            b.notes.append(f"El modelo citó un proyecto inexistente: {blk.id}.")
        elif blk.id not in seen_projects:
            seen_projects.add(blk.id)
            project_blocks.append(blk)
    if project_blocks:
        b.label("projects")
        for blk in project_blocks:
            proj = projects_by_id[blk.id]
            b.fixed("proj_title", [proj.id])
            if proj.tech:
                b.fixed("proj_tech", [proj.id])
            _bullets(b, blk, proj.id, {d.id for d in proj.details})
            if proj.url:
                b.fixed("proj_url", [proj.id])

    experience_section("management", "experience_management")

    # --- Formación (si el modelo no elige ninguna, se incluye toda) ---
    edu_by_id = {e.id: e for e in m.education}
    edu_ids = list(dict.fromkeys(i for i in output.education_ids if i in edu_by_id))
    if not edu_ids:
        edu_ids = list(edu_by_id)
    b.label("education")
    for eid in edu_ids:
        b.fixed("edu_title", [eid])
        b.fixed("edu_meta", [eid])
        for det in edu_by_id[eid].details:
            b.fixed("edu_detail", [det.id], parent_id=eid)

    # --- Certificaciones ---
    cert_ids = {c.id for c in m.certifications}
    chosen_certs = list(dict.fromkeys(i for i in output.certification_ids if i in cert_ids))
    if chosen_certs:
        b.label("certifications")
        for cid in chosen_certs:
            b.fixed("cert", [cid])

    # --- Idiomas: siempre todos ---
    if m.languages:
        b.label("languages")
        for lng in m.languages:
            b.fixed("language", [lng.id])

    return TailoredCV(language=lang, lines=b.lines, assembly_notes=b.notes)  # type: ignore[arg-type]


def _bullets(b: _Builder, block: BlockSelection | None, parent_id: str, valid_ids: set[str]) -> None:
    if block is None:
        return
    seen: set[str] = set()
    for bullet in block.bullets:
        if bullet.id not in valid_ids:
            b.notes.append(
                f"Se descartó un logro que no pertenece a «{parent_id}»: {bullet.id}."
            )
            continue
        if bullet.id in seen:
            continue
        seen.add(bullet.id)
        b.rewritten("bullet", [bullet.id], bullet.text, parent_id=parent_id)


# --------------------------------------------------------------------------
# Generación y regeneración
# --------------------------------------------------------------------------


def regenerate(
    doc: TailoredCV,
    report: ValidationReport,
    index: MasterIndex,
    client: LLMClient,
    settings: GenerationSettings,
    tracker: UsageTracker | None = None,
) -> tuple[TailoredCV, ValidationReport]:
    """Devuelve al modelo las líneas rechazadas, con el motivo, y revalida.

    Solo se regeneran líneas reformuladas. Tras `regeneration_rounds` rondas,
    lo que siga fallando se queda marcado: la interfaz lo pinta en rojo y la
    exportación queda bloqueada hasta que el usuario lo resuelva.
    """
    for round_number in range(1, settings.regeneration_rounds + 1):
        failing = [
            ln for ln in doc.lines
            if ln.mode == "rewritten" and report.errors_for(ln.uid)
        ]
        if not failing:
            break
        log.info("Regeneración %d: %d línea(s) rechazadas por el validador.",
                 round_number, len(failing))
        items = [
            {
                "uid": ln.uid,
                "allowed": index.allowed_text(ln.source_ids).replace("\n", " "),
                "original": ln.original_text,
                "text": ln.text,
                "errors": [i.message for i in report.errors_for(ln.uid)],
            }
            for ln in failing
        ]
        fixes = generate_structured(
            client,
            task="fix_lines",
            system=system_prompt(),
            prompt=render("fix", items=items, lang=doc.language),
            model_cls=FixOutput,
            retries=settings.json_retries,
            tracker=tracker,
        )
        failing_uids = {ln.uid for ln in failing}
        for fix in fixes.fixes:
            line = doc.line(fix.uid)
            if line is not None and fix.uid in failing_uids:
                line.text = " ".join(fix.text.split())
        report = validate_cv(doc, index)
    return doc, report


def tailor_cv(
    analysis: JobAnalysis,
    index: MasterIndex,
    client: LLMClient,
    settings: GenerationSettings,
    tracker: UsageTracker | None = None,
) -> tuple[TailoredCV, ValidationReport]:
    lang = analysis.language
    output = generate_structured(
        client,
        task="tailor_cv",
        system=system_prompt(),
        prompt=render("tailor", analysis=analysis, lang=lang,
                      catalogue=index.to_prompt(lang), summary_id=index.master.summary.id),
        model_cls=TailorOutput,
        retries=settings.json_retries,
        tracker=tracker,
    )
    doc = assemble(output, lang, index)
    report = validate_cv(doc, index)
    return regenerate(doc, report, index, client, settings, tracker)


def restore_original(line: Line) -> None:
    """Devuelve una línea reformulada a su texto del CV maestro."""
    if line.mode == "rewritten" and line.original_text:
        line.text = line.original_text
        line.manual_override = False
