"""Carga del CV maestro y construcción de su índice por identificador.

El índice (MasterIndex) es la pieza sobre la que descansa todo el mecanismo
anti-invención. Para cada identificador sabe responder a tres preguntas:

- ¿existe y de qué tipo es?             -> exists(), kind(), parent()
- ¿cuál es su texto en cada idioma?     -> text()
- ¿qué está permitido decir sobre él?   -> allowed_text()

La tercera es la clave: el "texto permitido" de un logro es su propio texto,
las tecnologías que declara y los datos de su puesto. Nada más. Por eso el
validador puede rechazar "PyTorch" dentro de un logro de unas prácticas donde
no se usó, aunque PyTorch sí figure en otra parte del CV.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from .errors import MasterCVError
from .i18n import LABELS, label_text
from .models import Loc, MasterCV
from .tech_lexicon import CASE_SENSITIVE, LEXICON
from .textutils import Term, make_term, norm

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
CONTACT_ID = "contact"


@dataclass
class Element:
    id: str
    kind: str
    parent_id: str | None
    main: Loc | None  # texto principal reformulable o mostrable
    allowed: list[str] = field(default_factory=list)  # fragmentos de texto permitido


def load_master(path: Path) -> MasterCV:
    """Lee y valida cv_master.yaml. Cualquier problema -> MasterCVError claro."""
    if not path.exists():
        raise MasterCVError(
            f"No se encuentra el CV maestro en {path}. Revisa la ruta en la configuración."
        )
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        where = ""
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            where = f" (línea {mark.line + 1}, columna {mark.column + 1})"
        raise MasterCVError(
            f"El CV maestro no es YAML válido{where}. Suele deberse a una sangría "
            "incorrecta o a unos dos puntos sin comillas dentro de un texto.",
            str(exc),
        ) from exc
    if not isinstance(raw, dict):
        raise MasterCVError("El CV maestro está vacío o no tiene la estructura esperada.")
    try:
        return MasterCV.model_validate(raw)
    except ValidationError as exc:
        lines = []
        for err in exc.errors()[:6]:
            loc = " > ".join(str(p) for p in err["loc"])
            lines.append(f"{loc}: {err['msg']}")
        raise MasterCVError(
            "El CV maestro tiene campos ausentes o incorrectos:\n- " + "\n- ".join(lines),
            str(exc),
        ) from exc


class MasterIndex:
    def __init__(self, master: MasterCV) -> None:
        self.master = master
        self.elements: dict[str, Element] = {}
        self._duplicates: list[str] = []
        self._build()
        if self._duplicates:
            raise MasterCVError(
                "Hay identificadores repetidos en el CV maestro: "
                + ", ".join(sorted(set(self._duplicates)))
            )
        bad = [i for i in self.elements if i != CONTACT_ID and not _ID_RE.match(i)]
        if bad:
            raise MasterCVError(
                "Identificadores no válidos (usa minúsculas, cifras y guiones): "
                + ", ".join(bad)
            )
        self._terms: list[Term] | None = None

    # ------------------------------------------------------------------ build

    def _add(self, element: Element) -> None:
        if element.id in self.elements:
            self._duplicates.append(element.id)
        self.elements[element.id] = element

    def _build(self) -> None:
        m = self.master
        c = m.contact
        self._add(
            Element(
                CONTACT_ID, "contact", None, None,
                [c.name, c.headline.all_text(), c.location.all_text(), c.email,
                 c.phone or "", c.linkedin or "", c.github or ""],
            )
        )
        self._add(Element(m.summary.id, "summary", None, m.summary.text,
                          [m.summary.text.all_text()]))

        for exp in m.experience:
            header = [exp.company, exp.title.all_text(), exp.dates.all_text()]
            children: list[str] = []
            for ach in exp.achievements:
                own = [ach.text.all_text(), *ach.tech]
                children.extend(own)
                self._add(Element(ach.id, "achievement", exp.id, ach.text,
                                  own + [exp.company, exp.title.all_text()]))
            self._add(Element(exp.id, "experience", None, exp.title, header + children))

        for proj in m.projects:
            header = [proj.name, proj.subtitle.all_text(), *proj.tech]
            children = []
            for det in proj.details:
                own = [det.text.all_text(), *det.tech]
                children.extend(own)
                self._add(Element(det.id, "project_detail", proj.id, det.text, own + header))
            self._add(Element(proj.id, "project", None, proj.subtitle, header + children))

        for edu in m.education:
            header = [edu.title.all_text(), edu.institution, edu.dates.all_text()]
            children = []
            for det in edu.details:
                own = [det.text.all_text(), *det.tech]
                children.extend(own)
                self._add(Element(det.id, "education_detail", edu.id, det.text,
                                  own + [edu.title.all_text(), edu.institution]))
            self._add(Element(edu.id, "education", None, edu.title, header + children))

        for cert in m.certifications:
            self._add(Element(cert.id, "certification", None, Loc(es=cert.name, en=cert.name),
                              [cert.name, cert.issuer or ""]))

        for group in m.skill_groups:
            names = []
            for skill in group.items:
                names.append(skill.name.all_text())
                self._add(Element(skill.id, "skill", group.id, skill.name,
                                  [skill.name.all_text()]))
            self._add(Element(group.id, "skill_group", None, group.name,
                              [group.name.all_text(), *names]))

        for lang in m.languages:
            self._add(Element(lang.id, "language", None, lang.name,
                              [lang.name.all_text(), lang.level.all_text()]))

    # ---------------------------------------------------------------- queries

    def exists(self, identifier: str) -> bool:
        if identifier.startswith("label:"):
            return identifier.removeprefix("label:") in LABELS
        return identifier in self.elements

    def kind(self, identifier: str) -> str | None:
        if identifier.startswith("label:"):
            return "label" if self.exists(identifier) else None
        element = self.elements.get(identifier)
        return element.kind if element else None

    def parent(self, identifier: str) -> str | None:
        element = self.elements.get(identifier)
        return element.parent_id if element else None

    def text(self, identifier: str, lang: str) -> tuple[str, bool]:
        """Texto principal del elemento en `lang` -> (texto, es_alternativo)."""
        if identifier.startswith("label:"):
            return (label_text(identifier, lang) or ""), False
        element = self.elements.get(identifier)
        if element is None or element.main is None:
            return "", False
        return element.main.get(lang)

    def allowed_text(self, identifiers: list[str]) -> str:
        """Todo lo que es legítimo afirmar a partir de estos elementos."""
        chunks: list[str] = []
        for identifier in identifiers:
            element = self.elements.get(identifier)
            if element:
                chunks.extend(c for c in element.allowed if c)
        return " \n ".join(chunks)

    def full_text(self) -> str:
        return self.allowed_text(list(self.elements))

    def evidence_text(self, identifier: str, lang: str = "es") -> str:
        """Descripción legible de un elemento, para el informe de encaje."""
        element = self.elements.get(identifier)
        if element is None:
            return ""
        m = self.master
        if element.kind == "experience":
            exp = next(e for e in m.experience if e.id == identifier)
            return f"{exp.title.get(lang)[0]} en {exp.company} ({exp.dates.get(lang)[0]})"
        if element.kind == "project":
            proj = next(p for p in m.projects if p.id == identifier)
            return f"Proyecto {proj.name}: {proj.subtitle.get(lang)[0]} [{', '.join(proj.tech)}]"
        if element.kind == "education":
            edu = next(e for e in m.education if e.id == identifier)
            return f"{edu.title.get(lang)[0]}, {edu.institution} ({edu.dates.get(lang)[0]})"
        if element.kind == "certification":
            cert = next(c for c in m.certifications if c.id == identifier)
            return f"Certificación: {cert.name}" + (f" ({cert.issuer})" if cert.issuer else "")
        if element.kind == "skill":
            return f"Habilidad: {element.main.get(lang)[0]}"  # type: ignore[union-attr]
        if element.kind == "language":
            lng = next(x for x in m.languages if x.id == identifier)
            return f"Idioma: {lng.name.get(lang)[0]} ({lng.level.get(lang)[0]})"
        if element.kind in ("achievement", "project_detail", "education_detail"):
            parent = self.elements[element.parent_id] if element.parent_id else None
            context = ""
            if parent is not None:
                context = f" [{self.evidence_text(parent.id, lang)}]"
            return element.main.get(lang)[0] + context  # type: ignore[union-attr]
        if element.main is not None:
            return element.main.get(lang)[0]
        return ""

    # ------------------------------------------------------- protected terms

    def protected_terms(self) -> list[Term]:
        """Léxico general + términos propios del CV (tecnologías, empresas...)."""
        if self._terms is not None:
            return self._terms
        merged: dict[str, tuple[str, list[str]]] = {}

        def register(canonical: str, aliases: list[str]) -> None:
            key = norm(canonical)
            # Si una forma ya es alias de un término del léxico, no se duplica.
            if key in merged:
                merged[key][1].extend(aliases)
            elif key in self._alias_owner:
                merged[self._alias_owner[key]][1].extend(aliases)
            else:
                merged[key] = (canonical, list(aliases))

        self._alias_owner: dict[str, str] = {}
        for canonical, aliases in LEXICON.items():
            merged[norm(canonical)] = (canonical, list(aliases))
            for alias in aliases:
                self._alias_owner[norm(alias)] = norm(canonical)

        m = self.master
        for group in m.skill_groups:
            if group.kind != "technical":
                continue
            for skill in group.items:
                forms = [f for f in (skill.name.es, skill.name.en) if f]
                register(forms[0], forms[1:])
        for exp in m.experience:
            register(exp.company, [])
            for ach in exp.achievements:
                for tech in ach.tech:
                    register(tech, [])
        for proj in m.projects:
            register(proj.name, [])
            for tech in proj.tech:
                register(tech, [])
            for det in proj.details:
                for tech in det.tech:
                    register(tech, [])
        for edu in m.education:
            register(edu.institution, [])
            for det in edu.details:
                for tech in det.tech:
                    register(tech, [])
        for cert in m.certifications:
            register(cert.name, [])

        self._terms = [
            make_term(canonical, aliases, CASE_SENSITIVE)
            for canonical, aliases in merged.values()
        ]
        return self._terms

    # ------------------------------------------------------------ prompt view

    def to_prompt(self, lang: str) -> str:
        """Catálogo compacto del CV maestro para incluirlo en los prompts."""
        m = self.master
        out: list[str] = []

        def loc(value: Loc) -> str:
            text, fallback = value.get(lang)
            return text + ("  (SIN VERSIÓN EN ESTE IDIOMA: tradúcelo con fidelidad)" if fallback else "")

        out.append("== RESUMEN ==")
        out.append(f"[{m.summary.id}] {loc(m.summary.text)}")
        out.append("\n== EXPERIENCIA ==")
        for exp in m.experience:
            out.append(f"[{exp.id}] {loc(exp.title)} | {exp.company} | {loc(exp.dates)} | categoría: {exp.category}")
            for ach in exp.achievements:
                tech = f"  {{tech: {', '.join(ach.tech)}}}" if ach.tech else ""
                out.append(f"    [{ach.id}] {loc(ach.text)}{tech}")
        out.append("\n== PROYECTOS ==")
        for proj in m.projects:
            out.append(f"[{proj.id}] {proj.name} - {loc(proj.subtitle)} | tech: {', '.join(proj.tech)}")
            for det in proj.details:
                out.append(f"    [{det.id}] {loc(det.text)}")
        out.append("\n== FORMACIÓN ==")
        for edu in m.education:
            out.append(f"[{edu.id}] {loc(edu.title)} | {edu.institution} | {loc(edu.dates)}")
            for det in edu.details:
                out.append(f"    [{det.id}] {loc(det.text)}")
        out.append("\n== CERTIFICACIONES ==")
        for cert in m.certifications:
            out.append(f"[{cert.id}] {cert.name}" + (f" | {cert.issuer}" if cert.issuer else ""))
        out.append("\n== HABILIDADES ==")
        for group in m.skill_groups:
            items = ", ".join(f"[{s.id}] {loc(s.name)}" for s in group.items)
            out.append(f"[{group.id}] {loc(group.name)}: {items}")
        out.append("\n== IDIOMAS ==")
        for lng in m.languages:
            out.append(f"[{lng.id}] {loc(lng.name)}: {loc(lng.level)}")
        return "\n".join(out)


def load_index(path: Path) -> MasterIndex:
    return MasterIndex(load_master(path))
