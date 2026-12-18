"""Fixtures compartidas. Ningún test usa la red ni un modelo real."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class _StubMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Stub()


class Stub(metaclass=_StubMeta):
    """Objeto permisivo: acepta cualquier argumento y cualquier atributo.

    Sirve de `page` falsa en el test de la interfaz y, si Flet no está
    instalado, de sustituto del módulo `flet` completo.
    """

    def __init__(self, *args, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)
        if "controls" not in kwargs:
            self.controls = list(args[0]) if args and isinstance(args[0], list) else []
        if "value" not in kwargs:
            self.value = args[0] if args and isinstance(args[0], str) else None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Stub()

    def __call__(self, *args, **kwargs):
        return Stub(*args, **kwargs)


try:  # pragma: no cover - depende del entorno
    import flet  # noqa: F401
    FLET_IS_REAL = True
except ImportError:
    stub_module = types.ModuleType("flet")
    stub_module.__getattr__ = lambda name: Stub  # type: ignore[attr-defined]
    sys.modules["flet"] = stub_module
    FLET_IS_REAL = False

from cvtailor.config import Settings  # noqa: E402
from cvtailor.llm import FakeLLM  # noqa: E402
from cvtailor.master import MasterIndex, load_index  # noqa: E402

EXAMPLE_ES = ROOT / "examples" / "01_es_python_datos"
EXAMPLE_EN = ROOT / "examples" / "02_en_junior_ml"


@pytest.fixture(scope="session")
def index() -> MasterIndex:
    return load_index(ROOT / "cv_master.yaml")


@pytest.fixture()
def settings(tmp_path) -> Settings:
    s = Settings()
    s.paths.master_cv = str(ROOT / "cv_master.yaml")
    s.paths.database = str(tmp_path / "historial.sqlite3")
    s.paths.output_dir = str(tmp_path / "salidas")
    s.paths.log_dir = str(tmp_path / "logs")
    return s


@pytest.fixture()
def fake_es() -> FakeLLM:
    return FakeLLM.from_directory(EXAMPLE_ES / "respuestas_modelo")


@pytest.fixture()
def fake_en() -> FakeLLM:
    return FakeLLM.from_directory(EXAMPLE_EN / "respuestas_modelo")


@pytest.fixture(scope="session")
def job_es() -> str:
    return (EXAMPLE_ES / "oferta.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def job_en() -> str:
    return (EXAMPLE_EN / "oferta.txt").read_text(encoding="utf-8")


import json  # noqa: E402

from cvtailor.models import TailoredCV, TailorOutput  # noqa: E402
from cvtailor.tailor import assemble  # noqa: E402


def load_json(example: Path, task: str) -> dict:
    return json.loads((example / "respuestas_modelo" / f"{task}.json").read_text(encoding="utf-8"))


@pytest.fixture()
def cv_en(index) -> TailoredCV:
    """CV en inglés del ejemplo 2: pasa el validador sin errores."""
    return assemble(TailorOutput.model_validate(load_json(EXAMPLE_EN, "tailor_cv")), "en", index)


@pytest.fixture()
def cv_es_raw(index) -> TailoredCV:
    """CV en español tal como lo devuelve el modelo: contiene UNA línea inválida."""
    return assemble(TailorOutput.model_validate(load_json(EXAMPLE_ES, "tailor_cv")), "es", index)


@pytest.fixture()
def cv_es(cv_es_raw) -> TailoredCV:
    """CV en español ya corregido (sin errores)."""
    fix = load_json(EXAMPLE_ES, "fix_lines")["fixes"][0]
    cv_es_raw.line(fix["uid"]).text = fix["text"]
    return cv_es_raw


def bullet(doc: TailoredCV, source_id: str):
    """Devuelve la línea reformulada cuyo origen principal es `source_id`."""
    return next(ln for ln in doc.lines if ln.mode == "rewritten" and ln.source_ids[0] == source_id)
