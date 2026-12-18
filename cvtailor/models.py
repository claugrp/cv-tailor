"""Modelos de datos (Pydantic) compartidos por toda la aplicación.

Hay cuatro familias:

1. CV maestro ......... lo que se lee de cv_master.yaml (fuente única de verdad).
2. Salidas del modelo . el JSON que se le exige al LLM en cada tarea.
3. Documentos ......... el CV adaptado y la carta, ya ensamblados línea a línea.
4. Validación ......... incidencias detectadas por el validador anti-invención.

Regla de diseño importante: en las salidas del modelo (familia 2) NO existe
ningún campo donde el LLM pueda escribir una empresa, un título, una fecha o
el nombre de una habilidad. Solo puede devolver identificadores del maestro y
el texto reformulado de resúmenes y logros. Lo que no tiene campo no se puede
inventar.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, model_validator

Lang = Literal["es", "en"]


# --------------------------------------------------------------------------
# 1. CV maestro
# --------------------------------------------------------------------------


class Loc(BaseModel):
    """Texto localizado. Puede faltar uno de los dos idiomas."""

    es: str | None = None
    en: str | None = None

    def get(self, lang: str) -> tuple[str, bool]:
        """Devuelve (texto, es_alternativo).

        `es_alternativo` vale True cuando no existe versión en `lang` y se
        devuelve la del otro idioma; quien llama decide si traduce o avisa.
        """
        wanted = getattr(self, lang, None)
        if wanted:
            return wanted, False
        other = self.en if lang == "es" else self.es
        return (other or ""), True

    def all_text(self) -> str:
        return " \n ".join(t for t in (self.es, self.en) if t)

    @model_validator(mode="after")
    def _at_least_one(self) -> "Loc":
        if not (self.es or self.en):
            raise ValueError("un texto localizado necesita al menos 'es' o 'en'")
        return self


def _coerce_loc(value: Any) -> Any:
    # Permite escribir en el YAML una cadena simple para textos que son
    # iguales en ambos idiomas (p. ej. "Data Intern" o "PyTorch").
    if isinstance(value, str):
        return {"es": value, "en": value}
    return value


LocText = Annotated[Loc, BeforeValidator(_coerce_loc)]


class Contact(BaseModel):
    name: str
    headline: LocText
    location: LocText
    email: str
    phone: str | None = None
    linkedin: str | None = None
    github: str | None = None


class Summary(BaseModel):
    id: str
    text: LocText


class Detail(BaseModel):
    """Un logro, viñeta o descripción: la unidad mínima reformulable."""

    id: str
    text: LocText
    tech: list[str] = Field(default_factory=list)


class Experience(BaseModel):
    id: str
    company: str
    title: LocText
    dates: LocText
    category: Literal["tech", "management"] = "tech"
    achievements: list[Detail] = Field(default_factory=list)


class Project(BaseModel):
    id: str
    name: str
    subtitle: LocText
    tech: list[str] = Field(default_factory=list)
    url: str | None = None
    details: list[Detail] = Field(default_factory=list)


class Education(BaseModel):
    id: str
    title: LocText
    institution: str
    dates: LocText
    details: list[Detail] = Field(default_factory=list)


class Certification(BaseModel):
    id: str
    name: str
    issuer: str | None = None


class Skill(BaseModel):
    id: str
    name: LocText


class SkillGroup(BaseModel):
    id: str
    name: LocText
    kind: Literal["technical", "soft"] = "technical"
    items: list[Skill]


class LanguageSkill(BaseModel):
    id: str
    name: LocText
    level: LocText


class MasterCV(BaseModel):
    contact: Contact
    summary: Summary
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    languages: list[LanguageSkill] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 2. Salidas estructuradas del modelo
# --------------------------------------------------------------------------

Seniority = Literal["intern", "junior", "mid", "senior", "lead", "unknown"]
WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]


class JobAnalysis(BaseModel):
    title: str = Field(min_length=1)
    company: str = "No consta"
    language: Lang
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    seniority: Seniority = "unknown"
    work_mode: WorkMode = "unknown"
    location: str | None = None
    signals: list[str] = Field(default_factory=list)


MatchStatus = Literal["cumple", "parcial", "no_consta"]


class RequirementMatch(BaseModel):
    # `ref` es la referencia que NOSOTROS asignamos al requisito (M1, N2...).
    # El texto y el tipo del requisito se recuperan por esa referencia, de
    # modo que el modelo no puede reescribir ni reclasificar los requisitos.
    ref: str
    status: MatchStatus
    evidence_ids: list[str] = Field(default_factory=list)
    justification: str = ""


class MatchOutput(BaseModel):
    matches: list[RequirementMatch]
    suggestions: list[str] = Field(default_factory=list)
    overall_comment: str = ""


class RewrittenText(BaseModel):
    source_ids: list[str] = Field(min_length=1)
    text: str = Field(min_length=1)


class BulletOut(BaseModel):
    id: str
    text: str = Field(min_length=1)


class BlockSelection(BaseModel):
    """Un puesto o proyecto elegido, con sus logros reformulados."""

    id: str
    bullets: list[BulletOut] = Field(default_factory=list)


class SkillSelection(BaseModel):
    group_id: str
    skill_ids: list[str] = Field(min_length=1)


class TailorOutput(BaseModel):
    summary: RewrittenText
    experience: list[BlockSelection] = Field(default_factory=list)
    projects: list[BlockSelection] = Field(default_factory=list)
    education_ids: list[str] = Field(default_factory=list)
    certification_ids: list[str] = Field(default_factory=list)
    skills: list[SkillSelection] = Field(default_factory=list)


class LineFix(BaseModel):
    uid: str
    text: str = Field(min_length=1)


class FixOutput(BaseModel):
    fixes: list[LineFix]


class LetterOutput(BaseModel):
    greeting: str = Field(min_length=1)
    paragraphs: list[str] = Field(min_length=1)
    closing: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 3. Documentos ensamblados
# --------------------------------------------------------------------------

LineMode = Literal["fixed", "rewritten", "label"]


class Line(BaseModel):
    """Una línea del CV adaptado, con su trazabilidad.

    - `source_ids`: identificadores del maestro de los que procede.
    - `mode`:
        fixed ...... dato copiado del maestro; no se puede alterar.
        rewritten .. texto reformulado por el LLM (o editado por el usuario).
        label ...... título de sección fijo de la plantilla.
    - `role`: indica al renderizador qué estilo aplicar y al validador cómo
      reconstruir el texto esperado de una línea fija.
    """

    uid: str
    role: str
    mode: LineMode
    text: str
    source_ids: list[str]
    parent_id: str | None = None
    original_text: str = ""
    translated: bool = False
    manual_override: bool = False


class TailoredCV(BaseModel):
    language: Lang
    lines: list[Line]
    assembly_notes: list[str] = Field(default_factory=list)

    def line(self, uid: str) -> Line | None:
        return next((ln for ln in self.lines if ln.uid == uid), None)


class Letter(BaseModel):
    language: Lang
    body: str
    signature: str
    evidence_ids: list[str] = Field(default_factory=list)
    manual_override: bool = False


class EvidenceItem(BaseModel):
    id: str
    text: str


class ReportMatch(BaseModel):
    requirement: str
    kind: Literal["must", "nice"]
    status: MatchStatus
    evidence: list[EvidenceItem] = Field(default_factory=list)
    justification: str = ""
    downgraded: bool = False


class FitReport(BaseModel):
    score: int = Field(ge=0, le=100)
    justification: str
    matches: list[ReportMatch]
    suggestions: list[str] = Field(default_factory=list)
    overall_comment: str = ""


# --------------------------------------------------------------------------
# 4. Validación
# --------------------------------------------------------------------------

Severity = Literal["error", "warning"]


class Issue(BaseModel):
    line_uid: str | None
    severity: Severity
    code: str
    message: str


class ValidationReport(BaseModel):
    issues: list[Issue] = Field(default_factory=list)

    def for_line(self, uid: str) -> list[Issue]:
        return [i for i in self.issues if i.line_uid == uid]

    def errors_for(self, uid: str) -> list[Issue]:
        return [i for i in self.for_line(uid) if i.severity == "error"]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    def error_uids(self) -> set[str | None]:
        return {i.line_uid for i in self.errors}


class UsageSummary(BaseModel):
    provider: str = ""
    model: str = ""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    by_task: dict[str, dict[str, int]] = Field(default_factory=dict)
