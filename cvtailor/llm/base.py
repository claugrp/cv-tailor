"""Contrato común de los modelos de lenguaje y contabilidad de tokens.

El resto de la aplicación solo conoce `LLMClient.complete()`. Que detrás haya
la API de Anthropic, un Ollama local o un modelo simulado en los tests es un
detalle que se decide en un único sitio (factory.py).
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..models import UsageSummary

log = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False


class LLMClient(ABC):
    provider: str = "base"
    model: str = ""

    @abstractmethod
    def complete(
        self,
        system: str,
        prompt: str,
        *,
        task: str,
        json_schema: dict | None = None,
    ) -> LLMResponse:
        """Envía un mensaje y devuelve el texto de la respuesta.

        `task` es una etiqueta ("analyze_job", "tailor_cv"...) que sirve para
        el registro de costes y para que el modelo simulado sepa qué responder.
        `json_schema` es opcional: los proveedores que saben forzar un esquema
        (Ollama) lo aprovechan; los demás lo ignoran porque el esquema ya va
        descrito en el prompt.
        """


class UsageTracker:
    """Acumula tokens y coste estimado de todas las llamadas de una oferta."""

    def __init__(
        self,
        provider: str,
        model: str,
        price_input_per_mtok: float = 0.0,
        price_output_per_mtok: float = 0.0,
    ) -> None:
        self.provider = provider
        self.model = model
        self.price_in = price_input_per_mtok
        self.price_out = price_output_per_mtok
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.by_task: dict[str, dict[str, int]] = {}

    def record(self, task: str, response: LLMResponse) -> None:
        self.calls += 1
        self.input_tokens += response.input_tokens
        self.output_tokens += response.output_tokens
        entry = self.by_task.setdefault(task, {"calls": 0, "input": 0, "output": 0})
        entry["calls"] += 1
        entry["input"] += response.input_tokens
        entry["output"] += response.output_tokens
        log.info(
            "LLM %s/%s tarea=%s tokens_entrada=%d tokens_salida=%d coste_acumulado=%.4f USD",
            self.provider, self.model, task,
            response.input_tokens, response.output_tokens, self.cost(),
        )

    def cost(self) -> float:
        return (
            self.input_tokens * self.price_in + self.output_tokens * self.price_out
        ) / 1_000_000

    def summary(self) -> UsageSummary:
        return UsageSummary(
            provider=self.provider,
            model=self.model,
            calls=self.calls,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            estimated_cost_usd=round(self.cost(), 6),
            by_task=self.by_task,
        )
