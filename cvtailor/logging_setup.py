"""Configuración del registro (logging): consola + archivo rotativo."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(log_dir: Path, level: str = "INFO") -> None:
    """Idempotente: puede llamarse más de una vez sin duplicar manejadores."""
    root = logging.getLogger()
    if getattr(root, "_cvtailor_configured", False):
        return
    log_dir.mkdir(parents=True, exist_ok=True)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    formatter = logging.Formatter(_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        log_dir / "cvtailor.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    root._cvtailor_configured = True  # type: ignore[attr-defined]
