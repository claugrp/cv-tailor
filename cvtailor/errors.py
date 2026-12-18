"""Jerarquía de errores de la aplicación.

Todas las excepciones "esperables" heredan de AppError y llevan un mensaje
pensado para mostrarse tal cual al usuario. Así la interfaz solo necesita un
`except AppError` para informar con claridad, y cualquier otra excepción se
trata como un fallo de programación (se registra con su traza completa).
"""

from __future__ import annotations


class AppError(Exception):
    """Error con un mensaje apto para el usuario final."""

    def __init__(self, user_message: str, detail: str = "") -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail


class ConfigError(AppError):
    """config.yaml ausente, mal formado o con valores no válidos."""


class MasterCVError(AppError):
    """cv_master.yaml ausente, YAML mal formado o estructura incorrecta."""


class JobTextError(AppError):
    """La oferta pegada está vacía o es demasiado corta para analizarla."""


class LLMError(AppError):
    """Error genérico al hablar con el modelo de lenguaje."""


class LLMConnectionError(LLMError):
    """No hay red, o el servidor (API u Ollama) no responde."""


class LLMAuthError(LLMError):
    """Clave de API ausente o rechazada."""


class LLMResponseError(LLMError):
    """El modelo respondió, pero no con el JSON que se le pidió."""


class ExportBlockedError(AppError):
    """Se intentó exportar un documento con errores de validación sin resolver."""
