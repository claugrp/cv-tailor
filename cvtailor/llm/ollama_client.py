"""Cliente de un modelo local servido por Ollama (sin coste por uso)."""

from __future__ import annotations

import logging

import requests

from ..errors import LLMConnectionError, LLMError
from .base import LLMClient, LLMResponse

log = logging.getLogger(__name__)


class OllamaClient(LLMClient):
    provider = "ollama"

    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        timeout_s: int = 600,
        temperature: float = 0.2,
        num_ctx: int = 8192,
        session: requests.Session | None = None,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.session = session or requests.Session()

    def complete(self, system, prompt, *, task, json_schema=None) -> LLMResponse:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            # Ollama admite un esquema JSON en `format` y restringe la salida
            # a él; con modelos pequeños mejora mucho la tasa de JSON válido.
            "format": json_schema if json_schema else "json",
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx},
        }
        try:
            resp = self.session.post(
                f"{self.host}/api/chat", json=payload, timeout=self.timeout_s
            )
        except requests.Timeout as exc:
            raise LLMConnectionError(
                "Ollama ha tardado demasiado. Los modelos locales son lentos sin GPU: "
                "prueba un modelo más pequeño o sube 'timeout_s' en config.yaml.",
                str(exc),
            ) from exc
        except requests.ConnectionError as exc:
            raise LLMConnectionError(
                f"No se puede conectar con Ollama en {self.host}. Comprueba que está "
                "instalado y en marcha (comando: ollama serve).",
                str(exc),
            ) from exc
        except requests.RequestException as exc:
            raise LLMError("Error de red al llamar a Ollama.", str(exc)) from exc

        if resp.status_code == 404:
            raise LLMError(
                f"Ollama no tiene descargado el modelo '{self.model}'. "
                f"Descárgalo con: ollama pull {self.model}",
                resp.text[:300],
            )
        if resp.status_code != 200:
            raise LLMError(f"Ollama devolvió el error {resp.status_code}.", resp.text[:300])

        try:
            data = resp.json()
            text = data["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("Ollama devolvió una respuesta ilegible.", str(exc)) from exc
        return LLMResponse(
            text=text,
            input_tokens=int(data.get("prompt_eval_count", 0) or 0),
            output_tokens=int(data.get("eval_count", 0) or 0),
            truncated=data.get("done_reason") == "length",
        )
