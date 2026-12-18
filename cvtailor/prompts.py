"""Plantillas de prompts (Jinja2).

Los prompts viven en archivos .j2 y no dentro del código por la misma razón
por la que el HTML no se escribe dentro de Python: se leen, se comparan y se
ajustan mucho mejor por separado. StrictUndefined hace que una variable que
falte sea un error inmediato en vez de un hueco silencioso en el prompt.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

_ENV = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "prompt_templates"),
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=False,
    keep_trailing_newline=True,
)


def render(name: str, **context) -> str:
    return _ENV.get_template(f"{name}.j2").render(**context)


def system_prompt() -> str:
    return render("system")
