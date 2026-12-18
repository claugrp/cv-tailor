"""Punto único donde se elige la implementación del modelo de lenguaje."""

from __future__ import annotations

from ..config import Settings
from ..errors import LLMAuthError
from .anthropic_client import AnthropicClient
from .base import LLMClient, UsageTracker
from .ollama_client import OllamaClient


def build_client(settings: Settings) -> LLMClient:
    if settings.provider == "ollama":
        o = settings.ollama
        return OllamaClient(
            model=o.model,
            host=o.host,
            timeout_s=o.timeout_s,
            temperature=settings.generation.temperature,
            num_ctx=o.num_ctx,
        )
    a = settings.anthropic
    key = settings.api_key()
    if not key:
        raise LLMAuthError(
            f"No se ha encontrado la clave de la API. Define la variable de entorno "
            f"{a.api_key_env} y reinicia la aplicación, o cambia a Ollama en Configuración."
        )
    return AnthropicClient(
        api_key=key,
        model=a.model,
        api_url=a.api_url,
        max_tokens=a.max_tokens,
        timeout_s=a.timeout_s,
    )


def build_tracker(settings: Settings, client: LLMClient) -> UsageTracker:
    if client.provider == "anthropic":
        a = settings.anthropic
        return UsageTracker(
            client.provider, client.model, a.price_input_per_mtok, a.price_output_per_mtok
        )
    return UsageTracker(client.provider, client.model)
