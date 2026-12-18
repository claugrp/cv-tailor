"""Validador anti-invención.

Es la pieza más importante de la aplicación y, a propósito, no usa ningún
modelo de lenguaje: son comprobaciones deterministas que comparan cada línea
generada con el elemento del CV maestro del que dice proceder.

La idea central es el "texto permitido" (MasterIndex.allowed_text): para una
línea que cita los identificadores X e Y, todo lo que afirme debe poder
encontrarse en lo que el maestro dice de X e Y.

Comprobaciones sobre cada línea del CV:

  Todas las líneas
    V1  tiene al menos un identificador y todos existen en el maestro.
  Líneas fijas (empresa, cargo, fechas, títulos, habilidades...)
    V2  el texto es idéntico al que se reconstruye desde el maestro.
  Líneas reformuladas (resumen y logros)
    V3  el logro pertenece al puesto o proyecto bajo el que aparece.
    V4  cifras: toda cifra de la línea existe en el texto permitido.
    V5  términos protegidos (tecnologías, empresas, títulos): todos constan
        en el texto permitido.
    V6  nombres propios y siglas nuevos (palabras con mayúsculas que no
        aparecen en el texto permitido).
    V7  meses: no se introducen fechas que no estén en el origen.
    V8  palabras que inflan el nivel (experto, avanzado...).
    V9  (aviso) deriva léxica: demasiado vocabulario ajeno al origen.

Los errores bloquean la exportación; los avisos solo se muestran.
"""

from __future__ import annotations

from .i18n import LABELS, TECH_PREFIX
from .master import CONTACT_ID, MasterIndex
from .models import Issue, Letter, Line, TailoredCV, ValidationReport
from .tech_lexicon import GENERIC_LETTER_PHRASES, INFLATION_TERMS
from .textutils import (
    contains_phrase,
    content_stems,
    find_term_objects,
    find_terms,
    month_names_in,
    norm,
    number_signatures,
    token_parts_set,
    tokenize,
    word_count,
)

DRIFT_THRESHOLD = 0.6
_ALLOWED_CAPITALIZED = {"i"}  # pronombre inglés "I"

REWRITABLE_KINDS = {"summary", "achievement", "project_detail"}


# --------------------------------------------------------------------------
# Reconstrucción de líneas fijas
# --------------------------------------------------------------------------


def fixed_text(role: str, source_ids: list[str], lang: str, index: MasterIndex) -> tuple[str, bool]:
    """Texto que DEBE tener una línea fija, reconstruido desde el maestro.

    Lo usan tanto el ensamblador (para crear la línea) como el validador (para
    comprobar que nadie la ha tocado). Al ser la misma función, es imposible
    que ambos discrepen. Devuelve (texto, usa_idioma_alternativo).
    """
    m = index.master
    first = source_ids[0] if source_ids else ""

    def loc(value) -> tuple[str, bool]:
        return value.get(lang)

    if role == "label":
        key = first.removeprefix("label:")
        return LABELS[key][lang], False
    if role == "name":
        return m.contact.name, False
    if role == "headline":
        return loc(m.contact.headline)
    if role == "contact_line":
        location, fb = loc(m.contact.location)
        parts = [location, m.contact.email, m.contact.phone, m.contact.linkedin, m.contact.github]
        return " | ".join(p for p in parts if p), fb

    if role in ("exp_title", "exp_meta"):
        exp = next(e for e in m.experience if e.id == first)
        if role == "exp_title":
            return loc(exp.title)
        dates, fb = loc(exp.dates)
        return f"{exp.company} | {dates}", fb

    if role in ("proj_title", "proj_tech", "proj_url"):
        proj = next(p for p in m.projects if p.id == first)
        if role == "proj_title":
            subtitle, fb = loc(proj.subtitle)
            return f"{proj.name} - {subtitle}", fb
        if role == "proj_tech":
            return f"{TECH_PREFIX[lang]}: {', '.join(proj.tech)}", False
        return proj.url or "", False

    if role == "skill_line":
        group = next(g for g in m.skill_groups if g.id == first)
        by_id = {s.id: s for s in group.items}
        names, fallback = [], False
        for sid in source_ids[1:]:
            name, fb = loc(by_id[sid].name)
            names.append(name)
            fallback = fallback or fb
        gname, fb = loc(group.name)
        return f"{gname}: {', '.join(names)}", fallback or fb

    if role in ("edu_title", "edu_meta"):
        edu = next(e for e in m.education if e.id == first)
        if role == "edu_title":
            return loc(edu.title)
        dates, fb = loc(edu.dates)
        return f"{edu.institution} | {dates}", fb
    if role == "edu_detail":
        return index.text(first, lang)

    if role == "cert":
        cert = next(c for c in m.certifications if c.id == first)
        return (f"{cert.name} - {cert.issuer}" if cert.issuer else cert.name), False
    if role == "language":
        lng = next(x for x in m.languages if x.id == first)
        name, fb1 = loc(lng.name)
        level, fb2 = loc(lng.level)
        return f"{name}: {level}", fb1 or fb2

    raise KeyError(f"rol de línea fija desconocido: {role}")


# --------------------------------------------------------------------------
# Comprobaciones de contenido (compartidas por CV y carta)
# --------------------------------------------------------------------------


def _new_numbers(text: str, allowed: str, lang: str) -> list[str]:
    # En el texto permitido se cuentan los numerales de ambos idiomas, porque
    # contiene las dos versiones del elemento.
    return sorted(number_signatures(text, lang) - number_signatures(allowed, None))


def _new_proper_nouns(text: str, allowed: str) -> list[str]:
    """Palabras con mayúsculas (nombres propios, siglas) ausentes del origen.

    La primera palabra de cada frase se ignora si solo lleva la inicial en
    mayúscula, porque ahí la mayúscula es ortográfica. Una sigla (ETL) o una
    palabra con mayúsculas internas (GraphQL) se comprueba siempre.
    """
    known = token_parts_set(allowed)
    suspicious: list[str] = []
    for token in tokenize(text):
        for position, part in enumerate(token.parts()):
            if not any(ch.isalpha() for ch in part):
                continue
            has_upper = any(ch.isupper() for ch in part)
            mixed = any(ch.isdigit() for ch in part)
            if not (has_upper or mixed):
                continue
            only_initial = part[0].isupper() and not any(ch.isupper() for ch in part[1:])
            if token.sentence_initial and position == 0 and only_initial and not mixed:
                continue
            key = norm(part)
            if key in known or key in _ALLOWED_CAPITALIZED:
                continue
            if part not in suspicious:
                suspicious.append(part)
    return suspicious


def _inflation(text: str, allowed: str) -> list[str]:
    return [
        term for term in INFLATION_TERMS
        if contains_phrase(text, term) and not contains_phrase(allowed, term)
    ]


def _drift_ratio(text: str, allowed: str) -> float:
    stems = content_stems(text)
    if len(stems) < 4:
        return 0.0
    known = set(content_stems(allowed))
    return sum(1 for s in stems if s not in known) / len(stems)


# --------------------------------------------------------------------------
# Validación del CV
# --------------------------------------------------------------------------


def validate_line(line: Line, lang: str, index: MasterIndex) -> list[Issue]:
    issues: list[Issue] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append(Issue(line_uid=line.uid, severity=severity, code=code, message=message))  # type: ignore[arg-type]

    # V1 - identificadores
    if not line.source_ids:
        add("error", "sin_identificador", "La línea no referencia ningún elemento del CV maestro.")
        return issues
    unknown = [i for i in line.source_ids if not index.exists(i)]
    if unknown:
        add("error", "id_inexistente",
            f"Identificador(es) que no existen en el CV maestro: {', '.join(unknown)}.")
        return issues

    # V2 - líneas fijas y títulos de sección
    if line.mode in ("fixed", "label"):
        try:
            expected, _ = fixed_text(line.role, line.source_ids, lang, index)
        except (KeyError, StopIteration, IndexError):
            add("error", "origen_incoherente",
                "Los identificadores de la línea no corresponden a su tipo.")
            return issues
        if line.text != expected:
            add("error", "dato_fijo_modificado",
                f"Este dato no puede modificarse. Valor del CV maestro: «{expected}».")
        return issues

    # ---- líneas reformuladas ----
    if not line.text.strip():
        add("error", "linea_vacia", "La línea está vacía.")
        return issues

    kinds = {index.kind(i) for i in line.source_ids}
    if line.role == "bullet":
        primary = line.source_ids[0]
        if index.kind(primary) not in ("achievement", "project_detail"):
            add("error", "origen_incoherente", f"«{primary}» no es un logro del CV maestro.")
            return issues
        # V3 - el logro pertenece al bloque bajo el que se muestra
        if len(line.source_ids) != 1 or index.parent(primary) != line.parent_id:
            add("error", "logro_fuera_de_sitio",
                "El logro no pertenece al puesto o proyecto bajo el que aparece.")
            return issues
    elif line.role == "summary":
        if "summary" not in kinds:
            add("error", "origen_incoherente",
                "El resumen debe citar el resumen del CV maestro entre sus orígenes.")
            return issues

    allowed = index.allowed_text(line.source_ids)
    text = line.text

    # V4 - cifras
    numbers = _new_numbers(text, allowed, lang)
    if numbers:
        add("error", "cifra_inventada",
            f"Cifra(s) que no constan en el elemento de origen: {', '.join(numbers)}.")

    # V5 - términos protegidos
    present = find_terms(text, index.protected_terms())
    backed_terms = find_term_objects(allowed, index.protected_terms())
    backed = {t.canonical for t in backed_terms}
    extra_terms = sorted(present - backed)
    if extra_terms:
        add("error", "termino_no_respaldado",
            "Tecnología o entidad que no consta en el elemento de origen: "
            f"{', '.join(extra_terms)}.")

    # V6 - nombres propios y siglas nuevos (sin repetir lo ya dicho en V5)
    reported = {norm(p) for t in extra_terms for p in t.replace("/", " ").split()}
    reported |= {norm(t) for t in extra_terms}
    # Las formas equivalentes de un término respaldado se admiten: si el origen
    # dice "Inteligencia Artificial", escribir "IA" no es inventar nada.
    synonyms = " ".join(form for t in backed_terms for form in t.forms)
    nouns = [n for n in _new_proper_nouns(text, allowed + " " + synonyms)
             if norm(n) not in reported]
    if nouns:
        add("error", "nombre_nuevo",
            f"Nombre propio o sigla que no aparece en el elemento de origen: {', '.join(nouns)}.")

    # V7 - meses
    months = sorted(month_names_in(text) - month_names_in(allowed))
    if months:
        add("error", "fecha_inventada",
            f"Mes que no consta en el elemento de origen: {', '.join(months)}.")

    # V8 - nivel inflado
    inflated = _inflation(text, allowed)
    if inflated:
        add("error", "nivel_inflado",
            f"Expresión que afirma un nivel que el CV maestro no declara: {', '.join(inflated)}.")

    # V9 - deriva léxica (solo aviso; no aplica a traducciones)
    if line.translated:
        add("warning", "traduccion_automatica",
            "El CV maestro no tiene este texto en el idioma de la oferta: es una "
            "traducción del modelo. Revísala.")
    else:
        ratio = _drift_ratio(text, allowed)
        if ratio > DRIFT_THRESHOLD:
            add("warning", "deriva_lexica",
                f"El {ratio:.0%} del vocabulario no procede del texto original. "
                "Comprueba que no se ha añadido información.")
    return issues


def validate_cv(doc: TailoredCV, index: MasterIndex) -> ValidationReport:
    issues: list[Issue] = []
    seen: set[str] = set()
    for line in doc.lines:
        if line.uid in seen:
            issues.append(Issue(line_uid=line.uid, severity="error", code="uid_duplicado",
                                message="Identificador interno de línea duplicado."))
        seen.add(line.uid)
        issues.extend(validate_line(line, doc.language, index))
    for note in doc.assembly_notes:
        issues.append(Issue(line_uid=None, severity="warning", code="nota_ensamblado", message=note))
    return ValidationReport(issues=issues)


def blocking_issues(doc: TailoredCV, report: ValidationReport) -> list[Issue]:
    """Errores que impiden exportar.

    Un error deja de bloquear solo si el usuario ha aceptado esa línea a mano
    (manual_override) y la línea es reformulable: los datos fijos no admiten
    excepción. Así nada sale "en silencio": o está limpio, o hay una decisión
    explícita del usuario que queda guardada en el historial.
    """
    overridable = {
        ln.uid for ln in doc.lines if ln.manual_override and ln.mode == "rewritten"
    }
    return [i for i in report.errors if i.line_uid not in overridable]


# --------------------------------------------------------------------------
# Validación de la carta
# --------------------------------------------------------------------------


def validate_letter(
    letter: Letter,
    index: MasterIndex,
    job_text: str,
    company: str,
    max_words: int = 250,
) -> ValidationReport:
    """La carta es texto libre, así que se valida contra TODO el CV maestro.

    Diferencia con el CV: en una carta es legítimo nombrar algo de la oferta
    ("me interesa vuestro trabajo con Kubernetes"). Por eso un término que
    está en la oferta pero no en el CV genera un aviso para que el usuario
    compruebe el contexto, y solo es error lo que no está en ningún sitio.
    """
    issues: list[Issue] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append(Issue(line_uid="letter", severity=severity, code=code, message=message))  # type: ignore[arg-type]

    text = letter.body
    if not text.strip():
        add("error", "carta_vacia", "La carta está vacía.")
        return ValidationReport(issues=issues)

    words = word_count(text)
    if words > max_words:
        add("error", "carta_larga", f"La carta tiene {words} palabras; el máximo es {max_words}.")

    master_text = index.full_text()
    lang = letter.language

    numbers = sorted(
        number_signatures(text, lang)
        - number_signatures(master_text, None)
        - number_signatures(job_text, lang)
    )
    if numbers:
        add("error", "cifra_inventada",
            f"Cifra(s) que no constan ni en el CV maestro ni en la oferta: {', '.join(numbers)}.")

    terms = index.protected_terms()
    present = find_terms(text, terms)
    in_master = find_terms(master_text, terms)
    in_job = find_terms(job_text, terms)
    invented = sorted(present - in_master - in_job)
    only_job = sorted((present - in_master) & in_job)
    if invented:
        add("error", "termino_no_respaldado",
            f"Menciona algo que no está ni en tu CV ni en la oferta: {', '.join(invented)}.")
    if only_job:
        add("warning", "termino_solo_en_oferta",
            f"Menciona términos de la oferta que no están en tu CV: {', '.join(only_job)}. "
            "Comprueba que la carta no los presenta como experiencia propia.")

    inflated = _inflation(text, master_text)
    if inflated:
        add("error", "nivel_inflado",
            f"Expresión que afirma un nivel que el CV maestro no declara: {', '.join(inflated)}.")

    generic = [p for p in GENERIC_LETTER_PHRASES if contains_phrase(text, p)]
    if generic:
        add("warning", "frase_generica", f"Frases de plantilla: {', '.join(generic)}.")

    if company and company != "No consta" and norm(company) not in norm(text):
        add("warning", "empresa_no_mencionada",
            f"La carta no menciona a la empresa ({company}).")

    unknown = [i for i in letter.evidence_ids if not index.exists(i)]
    if unknown:
        add("warning", "id_inexistente",
            f"El modelo citó evidencias que no existen: {', '.join(unknown)}.")
    return ValidationReport(issues=issues)


def letter_blocking_issues(letter: Letter, report: ValidationReport) -> list[Issue]:
    return [] if letter.manual_override else report.errors


__all__ = [
    "CONTACT_ID",
    "REWRITABLE_KINDS",
    "blocking_issues",
    "fixed_text",
    "letter_blocking_issues",
    "validate_cv",
    "validate_letter",
    "validate_line",
]
