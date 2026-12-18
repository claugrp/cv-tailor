"""Historial de ofertas procesadas en SQLite.

Una sola tabla. Los documentos (análisis, CV, carta, informe) se guardan como
JSON en columnas de texto: son estructuras anidadas que siempre se leen y se
escriben enteras, así que normalizarlas en varias tablas solo añadiría
complejidad. Lo que sí se consulta o se filtra (estado, fecha, empresa,
puntuación) tiene su propia columna.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from .errors import AppError
from .models import (
    FitReport,
    JobAnalysis,
    Letter,
    TailoredCV,
    UsageSummary,
)

STATUSES = ("pendiente", "postulado", "entrevista", "descartado", "oferta_recibida")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    title         TEXT NOT NULL,
    company       TEXT NOT NULL,
    language      TEXT NOT NULL,
    url           TEXT NOT NULL DEFAULT '',
    job_text      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pendiente'
                  CHECK (status IN ('pendiente','postulado','entrevista','descartado','oferta_recibida')),
    notes         TEXT NOT NULL DEFAULT '',
    fit_score     INTEGER NOT NULL DEFAULT 0,
    analysis_json TEXT NOT NULL,
    report_json   TEXT NOT NULL,
    cv_json       TEXT NOT NULL,
    letter_json   TEXT NOT NULL,
    usage_json    TEXT NOT NULL DEFAULT '{}',
    export_dir    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status);
"""


@dataclass
class ApplicationRecord:
    id: int
    created_at: str
    updated_at: str
    title: str
    company: str
    language: str
    url: str
    job_text: str
    status: str
    notes: str
    fit_score: int
    analysis: JobAnalysis
    report: FitReport
    cv: TailoredCV
    letter: Letter
    usage: UsageSummary
    export_dir: str


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class HistoryStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # Una conexión en memoria desaparece al cerrarse, así que en ese caso
        # (tests) se mantiene abierta una única conexión.
        self._memory_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory_conn.row_factory = sqlite3.Row
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        if self._memory_conn is not None:
            yield self._memory_conn
            self._memory_conn.commit()
            return
        # Conexión por operación: es barato en SQLite y evita compartir una
        # conexión entre el hilo de la interfaz y el hilo de trabajo.
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise AppError("No se ha podido escribir en el historial.", str(exc)) from exc
        finally:
            conn.close()

    # ------------------------------------------------------------- escritura

    def add(
        self,
        *,
        job_text: str,
        url: str,
        analysis: JobAnalysis,
        report: FitReport,
        cv: TailoredCV,
        letter: Letter,
        usage: UsageSummary | None = None,
    ) -> int:
        now = _now()
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO applications
                   (created_at, updated_at, title, company, language, url, job_text,
                    fit_score, analysis_json, report_json, cv_json, letter_json, usage_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (now, now, analysis.title, analysis.company, analysis.language, url.strip(),
                 job_text, report.score, analysis.model_dump_json(), report.model_dump_json(),
                 cv.model_dump_json(), letter.model_dump_json(),
                 (usage or UsageSummary()).model_dump_json()),
            )
            return int(cur.lastrowid)

    def _update(self, app_id: int, **fields) -> None:
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{name} = ?" for name in fields)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE applications SET {assignments} WHERE id = ?",
                (*fields.values(), app_id),
            )
            if cur.rowcount == 0:
                raise AppError(f"No existe la oferta {app_id} en el historial.")

    def set_status(self, app_id: int, status: str) -> None:
        if status not in STATUSES:
            raise AppError(f"Estado no válido: {status}.")
        self._update(app_id, status=status)

    def set_notes(self, app_id: int, notes: str) -> None:
        self._update(app_id, notes=notes)

    def save_documents(self, app_id: int, cv: TailoredCV, letter: Letter) -> None:
        self._update(app_id, cv_json=cv.model_dump_json(), letter_json=letter.model_dump_json())

    def set_export_dir(self, app_id: int, export_dir: str) -> None:
        self._update(app_id, export_dir=export_dir)

    def delete(self, app_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))

    # --------------------------------------------------------------- lectura

    @staticmethod
    def _record(row: sqlite3.Row) -> ApplicationRecord:
        return ApplicationRecord(
            id=row["id"], created_at=row["created_at"], updated_at=row["updated_at"],
            title=row["title"], company=row["company"], language=row["language"],
            url=row["url"], job_text=row["job_text"], status=row["status"],
            notes=row["notes"], fit_score=row["fit_score"],
            analysis=JobAnalysis.model_validate_json(row["analysis_json"]),
            report=FitReport.model_validate_json(row["report_json"]),
            cv=TailoredCV.model_validate_json(row["cv_json"]),
            letter=Letter.model_validate_json(row["letter_json"]),
            usage=UsageSummary.model_validate_json(row["usage_json"]),
            export_dir=row["export_dir"],
        )

    def get(self, app_id: int) -> ApplicationRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        return self._record(row) if row else None

    def list_applications(self, status: str | None = None) -> list[ApplicationRecord]:
        query = "SELECT * FROM applications"
        params: tuple = ()
        if status:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY created_at DESC, id DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._record(r) for r in rows]
