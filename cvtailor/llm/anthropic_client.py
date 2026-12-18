"""Cliente de la API de Anthropic (Messages API) sobre `requests`.

Se usa HTTP directo en lugar del SDK oficial por dos motivos: una dependencia
menos, y que la gestión de errores de red sea idéntica a la de Ollama.
"""

from __future__ import annotations

import logging

import requests

from ..errors import LLMAuthError, LLMConnectionError, LLMError
from .base import LLMClient, LLMResponse

log = logging.getLogger(__name__)

API_VERSION = "2023-06-01"


class AnthropicClient(LLMClient):
    provider = "anthropic"

    def __init__(
        self,
        api_key: str,
        model: str,
        api_url: str = "https://api.anthropic.com/v1/messages",
        max_tokens: int = 4096,
        timeout_s: int = 120,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.api_url = api_url
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.session = session or requests.Session()

    def complete(self, system, prompt, *, task, json_schema=None) -> LLMResponse:
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }
        try:
            resp = self.session.post(
                self.api_url, json=payload, headers=headers, timeout=self.timeout_s
            )
        except requests.Timeout as exc:
            raise LLMConnectionError(
                "La API de Anthropic no ha respondido a tiempo. Vuelve a intentarlo.",
                str(exc),
            ) from exc
        except requests.ConnectionError as exc:
            raise LLMConnectionError(
                "No hay conexión con la API de Anthropic. Comprueba tu conexión a "
                "internet o cambia al modelo local (Ollama) en Configuración.",
                str(exc),
            ) from exc
        except requests.RequestException as exc:
            raise LLMError("Error de red al llamar a la API de Anthropic.", str(exc)) from exc

        if resp.status_code != 200:
            raise self._error_for(resp)

        try:
            data = resp.json()
            text = "".join(
                block.get("text", "")
                for block in data.get("content", [])
                if block.get("type") == "text"
            )
            usage = data.get("usage", {})
        except (ValueError, AttributeError) as exc:
            raise LLMError("La API devolvió una respuesta ilegible.", str(exc)) from exc

        truncated = data.get("stop_reason") == "max_tokens"
        if truncated:
            log.warning("Respuesta truncada por max_tokens en la tarea %s", task)
        return LLMResponse(
            text=text,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            truncated=truncated,
        )

    def _error_for(self, resp: requests.Response) -> LLMError:
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except ValueError:
            detail = resp.text[:300]
        code = resp.status_code
        if code in (401, 403):
            return LLMAuthError(
                "La API de Anthropic ha rechazado la clave. Comprueba que la variable "
                "de entorno contiene una clave válida y con permisos.",
                detail,
            )
        if code == 404:
            return LLMError(
                f"El modelo '{self.model}' no existe o tu cuenta no tiene acceso. "
                "Cámbialo en Configuración.",
                detail,
            )
        if code == 400:
            return LLMError(f"La API ha rechazado la petición: {detail}", detail)
        if code == 429:
            return LLMError(
                "Has alcanzado el límite de uso de la API. Espera un minuto y reintenta.",
                detail,
            )
        if code >= 500:
            return LLMConnectionError(
                "La API de Anthropic está saturada o caída en este momento. "
                "Reintenta en unos minutos.",
                detail,
            )
        return LLMError(f"Error {code} de la API de Anthropic: {detail}", detail)
