"""Capa de abstracción del modelo de lenguaje."""

from .base import LLMClient, LLMResponse, UsageTracker
from .factory import build_client, build_tracker
from .fake import FakeLLM
from .structured import generate_structured

__all__ = [
    "LLMClient",
    "LLMResponse",
    "UsageTracker",
    "build_client",
    "build_tracker",
    "FakeLLM",
    "generate_structured",
]
