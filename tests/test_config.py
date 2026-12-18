"""Configuración: valores por defecto, guardado y errores."""

import pytest

from cvtailor.config import Settings, load_settings, save_settings
from cvtailor.errors import ConfigError
from conftest import ROOT


def test_shipped_config_is_valid_and_has_no_secrets():
    settings = load_settings(ROOT / "config.yaml")
    assert settings.provider in ("anthropic", "ollama")
    assert settings.anthropic.api_key_env == "ANTHROPIC_API_KEY"
    assert "sk-ant" not in (ROOT / "config.yaml").read_text(encoding="utf-8")


def test_roundtrip_and_defaults(tmp_path):
    assert load_settings(tmp_path / "no_existe.yaml") == Settings()
    settings = Settings(provider="ollama")
    settings.ollama.model = "qwen2.5:7b"
    save_settings(settings, tmp_path / "c.yaml")
    assert load_settings(tmp_path / "c.yaml") == settings


@pytest.mark.parametrize("content, fragment", [
    ("provider: [sin cerrar", "YAML válido"),
    ("provider: gpt", "valores no válidos"),
    ("- solo\n- una lista", "mapa"),
])
def test_bad_config_is_reported(tmp_path, content, fragment):
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=fragment):
        load_settings(path)
