"""Modelo simulado: devuelve respuestas preparadas, sin red.

Sirve para dos cosas:
- los tests (comportamiento reproducible, incluidas respuestas defectuosas);
- el modo de demostración, que reproduce las respuestas guardadas de los
  ejemplos (ver scripts/run_example.py).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..errors import LLMError
from .base import LLMClient, LLMResponse


class FakeLLM(LLMClient):
    provider = "simulado"
    model = "fake-1"

    def __init__(self, responses: dict[str, list]) -> None:
        # Por cada tarea, una cola de respuestas (str o dict/list -> JSON).
        self.responses = {task: list(items) for task, items in responses.items()}
        self.calls: list[dict] = []

    def complete(self, system, prompt, *, task, json_schema=None) -> LLMResponse:
        self.calls.append({"task": task, "system": system, "prompt": prompt})
        queue = self.responses.get(task)
        if not queue:
            raise LLMError(f"El modelo simulado no tiene respuesta para la tarea '{task}'.")
        item = queue.pop(0)
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        # Estimación burda (1 token ~ 4 caracteres) para poder probar el
        # registro de costes sin llamar a ninguna API.
        return LLMResponse(
            text=text,
            input_tokens=(len(system) + len(prompt)) // 4,
            output_tokens=len(text) // 4,
        )

    @classmethod
    def from_directory(cls, directory: Path) -> "FakeLLM":
        """Carga <tarea>.json (una respuesta) o <tarea>.N.json (varias, en orden)."""
        responses: dict[str, list] = {}
        for path in sorted(directory.glob("*.json")):
            task = path.name.split(".")[0]
            responses.setdefault(task, []).append(
                json.loads(path.read_text(encoding="utf-8"))
            )
        return cls(responses)
