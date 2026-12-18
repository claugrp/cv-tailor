"""Salidas estructuradas: JSON validado con Pydantic y reintento controlado.

Un LLM devuelve texto. Para poder fiarnos de ese texto hacen falta tres pasos:

1. Extraer el JSON (los modelos a veces lo envuelven en ``` o añaden frases).
2. Validarlo contra un modelo Pydantic (tipos, campos obligatorios, enums).
3. Si falla, devolverle al modelo SU respuesta junto con el error concreto y
   pedirle que la corrija. Se repite un número acotado de veces; si no lo
   consigue, se lanza LLMResponseError en vez de continuar con datos dudosos.
"""

from __future__ import annotations

import json
import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..errors import LLMResponseError
from .base import LLMClient, UsageTracker

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_SCHEMA_INSTRUCTIONS = (
    "\n\n---\nFORMATO DE SALIDA OBLIGATORIO\n"
    "Responde ÚNICAMENTE con un objeto JSON válido que cumpla este esquema "
    "(JSON Schema). Sin texto antes ni después, sin bloques ```.\n{schema}"
)


def extract_json(text: str) -> str:
    """Devuelve el primer objeto JSON equilibrado que aparezca en `text`."""
    start = text.find("{")
    if start == -1:
        raise ValueError("la respuesta no contiene ningún objeto JSON")
    depth = 0
    in_string = False
    escaped = False
    for pos in range(start, len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : pos + 1]
    raise ValueError("el objeto JSON está incompleto (respuesta truncada)")


def generate_structured(
    client: LLMClient,
    *,
    task: str,
    system: str,
    prompt: str,
    model_cls: type[T],
    retries: int = 2,
    tracker: UsageTracker | None = None,
) -> T:
    schema = model_cls.model_json_schema()
    base_prompt = prompt + _SCHEMA_INSTRUCTIONS.format(
        schema=json.dumps(schema, ensure_ascii=False)
    )
    current_prompt = base_prompt
    last_error = ""

    for attempt in range(retries + 1):
        response = client.complete(system, current_prompt, task=task, json_schema=schema)
        if tracker is not None:
            tracker.record(task, response)
        try:
            payload = json.loads(extract_json(response.text))
            return model_cls.model_validate(payload)
        except (ValueError, ValidationError) as exc:
            last_error = _describe(exc)
            log.warning(
                "JSON no válido en la tarea %s (intento %d de %d): %s",
                task, attempt + 1, retries + 1, last_error,
            )
            current_prompt = (
                f"{base_prompt}\n\n---\nTu respuesta anterior NO era válida.\n"
                f"Respuesta anterior:\n{response.text[:3000]}\n\n"
                f"Error detectado:\n{last_error}\n\n"
                "Devuelve de nuevo el JSON completo y corregido, y nada más."
            )

    raise LLMResponseError(
        "El modelo no ha devuelto una respuesta con el formato esperado tras "
        f"{retries + 1} intentos. Con modelos locales pequeños ocurre a veces: "
        "reintenta o prueba un modelo más capaz.",
        last_error,
    )


def _describe(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = []
        for err in exc.errors()[:8]:
            loc = ".".join(str(p) for p in err["loc"])
            parts.append(f"- {loc}: {err['msg']}")
        return "\n".join(parts)
    return str(exc)
