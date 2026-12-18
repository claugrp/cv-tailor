"""Carga y guardado de la configuración (config.yaml).

La clave de la API NUNCA se guarda aquí: en el archivo solo figura el NOMBRE
de la variable de entorno que la contiene.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from .errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


class AnthropicSettings(BaseModel):
    model: str = "claude-sonnet-5-5"
    api_key_env: str = "ANTHROPIC_API_KEY"
    api_url: str = "https://api.anthropic.com/v1/messages"
    max_tokens: int = Field(default=4096, ge=256, le=32000)
    timeout_s: int = Field(default=120, ge=5)
    # Precios en USD por millón de tokens. Son valores editables: compruébalos
    # en la página oficial de precios antes de fiarte del coste estimado.
    price_input_per_mtok: float = Field(default=2.0, ge=0)
    price_output_per_mtok: float = Field(default=10.0, ge=0)


class OllamaSettings(BaseModel):
    host: str = "http://localhost:11434"
    model: str = "llama3.1:8b"
    timeout_s: int = Field(default=600, ge=5)
    num_ctx: int = Field(default=8192, ge=2048)


class GenerationSettings(BaseModel):
    json_retries: int = Field(default=2, ge=0, le=5)
    regeneration_rounds: int = Field(default=2, ge=0, le=5)
    letter_max_words: int = Field(default=250, ge=50, le=600)
    min_job_chars: int = Field(default=200, ge=50)
    min_job_words: int = Field(default=40, ge=10)
    temperature: float = Field(default=0.2, ge=0, le=1)


class PathSettings(BaseModel):
    master_cv: str = "cv_master.yaml"
    database: str = "data/historial.sqlite3"
    output_dir: str = "salidas"
    log_dir: str = "logs"


class Settings(BaseModel):
    provider: Literal["anthropic", "ollama"] = "anthropic"
    anthropic: AnthropicSettings = AnthropicSettings()
    ollama: OllamaSettings = OllamaSettings()
    generation: GenerationSettings = GenerationSettings()
    paths: PathSettings = PathSettings()
    log_level: str = "INFO"

    def resolve(self, relative: str) -> Path:
        """Convierte una ruta de la configuración en absoluta respecto al proyecto."""
        path = Path(relative).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    def api_key(self) -> str | None:
        value = os.environ.get(self.anthropic.api_key_env, "").strip()
        return value or None


def load_settings(path: Path | None = None) -> Settings:
    """Lee config.yaml. Si no existe, devuelve los valores por defecto."""
    path = path or DEFAULT_CONFIG_PATH
    if not path.exists():
        return Settings()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(
            f"El archivo de configuración {path.name} no es YAML válido.", str(exc)
        ) from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name} debe contener un mapa de claves y valores.")
    try:
        return Settings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(
            f"{path.name} tiene valores no válidos: {_short(exc)}", str(exc)
        ) from exc


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = path or DEFAULT_CONFIG_PATH
    header = (
        "# Configuración de CV Tailor. La clave de la API no se guarda aquí:\n"
        "# 'api_key_env' es el NOMBRE de la variable de entorno que la contiene.\n"
    )
    body = yaml.safe_dump(settings.model_dump(), allow_unicode=True, sort_keys=False)
    path.write_text(header + body, encoding="utf-8")


def _short(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:4]:
        loc = ".".join(str(p) for p in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)
