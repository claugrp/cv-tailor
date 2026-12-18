"""Textos fijos de la plantilla del CV en cada idioma.

Los títulos de sección también llevan identificador ("label:<clave>") para
cumplir la regla de que TODA línea del CV generado tenga un origen conocido.
"""

from __future__ import annotations

LABELS: dict[str, dict[str, str]] = {
    "summary": {"es": "Perfil profesional", "en": "Professional Summary"},
    "skills": {"es": "Habilidades", "en": "Skills"},
    "experience_tech": {
        "es": "Experiencia en desarrollo y datos",
        "en": "Experience in Development and Data",
    },
    "projects": {"es": "Proyectos", "en": "Projects"},
    "experience_management": {
        "es": "Experiencia en gestión",
        "en": "Management Experience",
    },
    "education": {"es": "Formación", "en": "Education"},
    "certifications": {"es": "Certificaciones", "en": "Certifications"},
    "languages": {"es": "Idiomas", "en": "Languages"},
}

TECH_PREFIX = {"es": "Tecnologías", "en": "Technologies"}

STATUS_LABELS = {
    "pendiente": "Pendiente",
    "postulado": "Postulado",
    "entrevista": "Entrevista",
    "descartado": "Descartado",
    "oferta_recibida": "Oferta recibida",
}


def label_id(key: str) -> str:
    return f"label:{key}"


def label_text(label_identifier: str, lang: str) -> str | None:
    key = label_identifier.removeprefix("label:")
    entry = LABELS.get(key)
    return entry.get(lang) if entry else None
