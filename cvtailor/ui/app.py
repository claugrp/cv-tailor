"""Interfaz de escritorio con Flet (API de la serie 0.28).

La interfaz no contiene lógica de negocio: recoge datos, llama a pipeline /
export / history y pinta el resultado. Tres ideas la organizan:

1. El trabajo lento (llamadas al modelo) corre en un hilo aparte con
   page.run_thread, para que la ventana no se congele.
2. El editor del CV pinta una fila por cada `Line` del documento. Solo las
   líneas reformuladas son editables; los datos fijos se muestran, no se tocan.
3. Cada vez que se sale de un campo se vuelve a ejecutar el validador y se
   repintan los bordes: rojo = error que bloquea la exportación, ámbar = aviso.
"""

from __future__ import annotations

import logging
import os
import platform
import subprocess
from pathlib import Path

import flet as ft

from ..config import DEFAULT_CONFIG_PATH, Settings, load_settings, save_settings
from ..errors import AppError, ExportBlockedError
from ..export import export_documents
from ..history import STATUSES, ApplicationRecord, HistoryStore
from ..i18n import STATUS_LABELS
from ..llm import build_client
from ..logging_setup import setup_logging
from ..master import MasterIndex, load_index
from ..models import Letter, Line, TailoredCV, ValidationReport
from ..pipeline import ProcessResult, process_offer
from ..report import render_report_md
from ..tailor import restore_original
from ..textutils import word_count
from ..validator import (
    blocking_issues,
    letter_blocking_issues,
    validate_cv,
    validate_letter,
)

log = logging.getLogger(__name__)

RED = ft.Colors.RED_600
AMBER = ft.Colors.AMBER_800
GREEN = ft.Colors.GREEN_700
GREY = ft.Colors.GREY_600


def open_folder(path: Path) -> None:
    """Abre una carpeta en el explorador de archivos del sistema."""
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        log.warning("No se pudo abrir la carpeta %s: %s", path, exc)


class CVTailorApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.settings: Settings = Settings()
        self.index: MasterIndex | None = None
        self.history: HistoryStore | None = None
        self.startup_error = ""

        # Estado de la oferta abierta en la pestaña de revisión.
        self.result: ProcessResult | None = None
        self.app_id: int | None = None
        self.export_dir: Path | None = None
        self.line_widgets: dict[str, dict] = {}

        self._load_backend()
        self._build()

    # ------------------------------------------------------------------ init

    def _load_backend(self) -> None:
        errors: list[str] = []
        try:
            self.settings = load_settings()
        except AppError as exc:
            errors.append(exc.user_message)
        setup_logging(self.settings.resolve(self.settings.paths.log_dir), self.settings.log_level)
        try:
            self.index = load_index(self.settings.resolve(self.settings.paths.master_cv))
        except AppError as exc:
            self.index = None
            errors.append(exc.user_message)
        try:
            self.history = HistoryStore(self.settings.resolve(self.settings.paths.database))
        except Exception as exc:  # noqa: BLE001 - se informa y se continúa sin historial
            log.exception("No se pudo abrir el historial")
            errors.append(f"No se pudo abrir el historial: {exc}")
        self.startup_error = "\n".join(errors)

    def _build(self) -> None:
        page = self.page
        page.title = "CV Tailor - adapta tu CV sin inventar nada"
        page.window.width = 1180
        page.window.height = 860
        page.padding = 12
        page.theme_mode = ft.ThemeMode.LIGHT

        self.banner = ft.Container(
            content=ft.Text(self.startup_error, color=ft.Colors.WHITE, selectable=True),
            bgcolor=RED, padding=10, border_radius=6, visible=bool(self.startup_error),
        )
        self.tabs = ft.Tabs(
            selected_index=0,
            animation_duration=150,
            expand=True,
            tabs=[
                ft.Tab(text="Nueva oferta", content=self._build_new_tab()),
                ft.Tab(text="Revisión y exportación", content=self._build_review_tab()),
                ft.Tab(text="Historial", content=self._build_history_tab()),
                ft.Tab(text="Configuración", content=self._build_settings_tab()),
            ],
        )
        page.add(self.banner, self.tabs)
        self._refresh_history()

    # ------------------------------------------------------------- utilidades

    def _snack(self, message: str) -> None:
        self.page.open(ft.SnackBar(ft.Text(message)))

    def _dialog(self, title: str, message: str, detail: str = "") -> None:
        content: list[ft.Control] = [ft.Text(message, selectable=True)]
        if detail:
            content.append(ft.Text(detail, size=12, color=GREY, selectable=True))
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title),
            content=ft.Column(content, tight=True, scroll=ft.ScrollMode.AUTO, width=560),
        )
        dialog.actions = [ft.TextButton("Cerrar", on_click=lambda e: self.page.close(dialog))]
        self.page.open(dialog)

    def _show_error(self, exc: Exception) -> None:
        if isinstance(exc, AppError):
            log.warning("%s | %s", exc.user_message, exc.detail)
            self._dialog("No se ha podido completar", exc.user_message, exc.detail)
        else:
            log.exception("Error inesperado")
            self._dialog(
                "Error inesperado",
                "Ha ocurrido un error que la aplicación no esperaba. El detalle "
                "completo está en logs/cvtailor.log.",
                f"{type(exc).__name__}: {exc}",
            )

    # ============================================================ NUEVA OFERTA

    def _build_new_tab(self) -> ft.Control:
        self.job_field = ft.TextField(
            label="Texto de la oferta (pégalo completo)",
            multiline=True, min_lines=16, max_lines=22, text_size=13,
        )
        self.url_field = ft.TextField(
            label="URL de la oferta (opcional; solo se guarda como referencia, no se visita)",
        )
        self.run_button = ft.FilledButton(
            "Analizar y generar", icon=ft.Icons.PLAY_ARROW, on_click=self._on_run
        )
        self.progress_ring = ft.ProgressRing(width=20, height=20, visible=False)
        self.progress_text = ft.Text("", color=GREY)
        self.provider_text = ft.Text(self._provider_summary(), size=12, color=GREY)
        return ft.Container(
            padding=12,
            content=ft.Column(
                [
                    ft.Text(
                        "La aplicación no visita portales de empleo ni envía candidaturas: "
                        "tú pegas la oferta, revisas el resultado y te postulas a mano.",
                        size=12, color=GREY,
                    ),
                    self.job_field,
                    self.url_field,
                    ft.Row([self.run_button, self.progress_ring, self.progress_text]),
                    self.provider_text,
                ],
                scroll=ft.ScrollMode.AUTO, expand=True,
            ),
        )

    def _provider_summary(self) -> str:
        s = self.settings
        if s.provider == "ollama":
            return f"Modelo activo: Ollama local ({s.ollama.model}) en {s.ollama.host}. Sin coste."
        key = "clave detectada" if s.api_key() else f"FALTA la variable {s.anthropic.api_key_env}"
        return f"Modelo activo: API de Anthropic ({s.anthropic.model}); {key}."

    def _on_run(self, e: ft.ControlEvent) -> None:
        if self.index is None:
            self._dialog("CV maestro no disponible",
                         "Corrige cv_master.yaml y pulsa «Recargar CV maestro» en Configuración.",
                         self.startup_error)
            return
        self.run_button.disabled = True
        self.progress_ring.visible = True
        self.progress_text.value = "Preparando..."
        self.page.update()
        self.page.run_thread(self._worker, self.job_field.value or "", self.url_field.value or "")

    def _set_progress(self, message: str) -> None:
        self.progress_text.value = message
        self.page.update()

    def _worker(self, job_text: str, url: str) -> None:
        """Se ejecuta en un hilo secundario: aquí están las llamadas lentas."""
        try:
            assert self.index is not None
            client = build_client(self.settings)
            result = process_offer(job_text, url, self.index, client, self.settings,
                                   progress=self._set_progress)
            app_id = None
            if self.history is not None:
                app_id = self.history.add(
                    job_text=result.job_text, url=result.url, analysis=result.analysis,
                    report=result.report, cv=result.cv, letter=result.letter, usage=result.usage,
                )
            self._open_result(result, app_id, None)
            self.tabs.selected_index = 1
            self._refresh_history()
            self.progress_text.value = "Hecho. Revisa el resultado en la pestaña siguiente."
        except Exception as exc:  # noqa: BLE001 - toda excepción se muestra al usuario
            self.progress_text.value = ""
            self._show_error(exc)
        finally:
            self.run_button.disabled = False
            self.progress_ring.visible = False
            self.page.update()

    # ================================================================ REVISIÓN

    def _build_review_tab(self) -> ft.Control:
        self.review_title = ft.Text("Todavía no hay ninguna oferta abierta.", size=18,
                                    weight=ft.FontWeight.BOLD)
        self.review_status = ft.Text("", size=13)
        self.export_button = ft.FilledButton("Exportar PDF", icon=ft.Icons.PICTURE_AS_PDF,
                                             on_click=self._on_export, disabled=True)
        self.save_button = ft.OutlinedButton("Guardar cambios", icon=ft.Icons.SAVE,
                                             on_click=self._on_save, disabled=True)
        self.folder_button = ft.TextButton("Abrir carpeta", icon=ft.Icons.FOLDER_OPEN,
                                           on_click=self._on_open_folder, visible=False)

        self.cv_list = ft.ListView(expand=True, spacing=4, padding=8)
        self.cv_notes = ft.Text("", size=12, color=AMBER, selectable=True)

        self.letter_field = ft.TextField(
            multiline=True, min_lines=14, max_lines=20, text_size=13,
            on_change=self._on_letter_change, on_blur=self._on_letter_blur,
        )
        self.letter_counter = ft.Text("", size=12, color=GREY)
        self.letter_issues = ft.Column([], spacing=2)
        self.letter_override = ft.Checkbox(
            label="He revisado la carta y la acepto tal como está, bajo mi responsabilidad",
            value=False, visible=False, on_change=self._on_letter_override,
        )
        self.report_view = ft.Markdown(
            "", selectable=True, extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
        )

        inner = ft.Tabs(
            selected_index=0, animation_duration=150, expand=True,
            tabs=[
                ft.Tab(text="CV adaptado", content=ft.Column(
                    [
                        ft.Text(
                            "Los campos de texto son líneas reformuladas y puedes editarlas. "
                            "El texto gris son datos fijos del CV maestro: para cambiarlos, "
                            "edita cv_master.yaml. Rojo = bloquea la exportación.",
                            size=12, color=GREY,
                        ),
                        self.cv_notes,
                        self.cv_list,
                    ], expand=True)),
                ft.Tab(text="Carta", content=ft.Container(padding=8, content=ft.Column(
                    [self.letter_field, self.letter_counter, self.letter_issues,
                     self.letter_override],
                    scroll=ft.ScrollMode.AUTO, expand=True))),
                ft.Tab(text="Informe de encaje", content=ft.Container(
                    padding=8,
                    content=ft.Column([self.report_view], scroll=ft.ScrollMode.AUTO, expand=True))),
            ],
        )
        header = ft.Row(
            [
                ft.Column([self.review_title, self.review_status], expand=True, spacing=2),
                self.folder_button, self.save_button, self.export_button,
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Container(padding=8, content=ft.Column([header, inner], expand=True))

    def _open_result(self, result: ProcessResult, app_id: int | None, export_dir: str | None) -> None:
        self.result = result
        self.app_id = app_id
        self.export_dir = Path(export_dir) if export_dir else None
        a = result.analysis
        self.review_title.value = f"{a.title} - {a.company}  |  Encaje: {result.report.score}/100"
        self.letter_field.value = result.letter.body
        self.letter_override.value = result.letter.manual_override
        self._rebuild_cv_list()
        self._revalidate()
        self.save_button.disabled = app_id is None
        self.folder_button.visible = bool(self.export_dir and self.export_dir.exists())
        self.page.update()

    # ---- editor del CV ----

    def _rebuild_cv_list(self) -> None:
        assert self.result is not None
        self.cv_list.controls.clear()
        self.line_widgets.clear()
        for line in self.result.cv.lines:
            self.cv_list.controls.append(self._line_control(line))

    def _line_control(self, line: Line) -> ft.Control:
        origin = ft.Text(f"origen: {', '.join(line.source_ids)}", size=10, color=GREY)
        issues = ft.Column([], spacing=1)

        if line.mode == "label":
            return ft.Container(
                padding=ft.padding.only(top=12),
                content=ft.Text(line.text, size=15, weight=ft.FontWeight.BOLD),
            )
        if line.mode == "fixed":
            weight = ft.FontWeight.BOLD if line.role in (
                "name", "exp_title", "proj_title", "edu_title") else ft.FontWeight.NORMAL
            self.line_widgets[line.uid] = {"issues": issues}
            return ft.Column(
                [ft.Text(line.text, color=ft.Colors.GREY_800, weight=weight, selectable=True),
                 issues],
                spacing=0,
            )

        field = ft.TextField(
            value=line.text, multiline=True, min_lines=1, max_lines=6, text_size=13, dense=True,
            on_change=lambda e, ln=line: self._on_line_change(ln, e.control.value),
            on_blur=lambda e: self._revalidate(update=True),
        )
        override = ft.Checkbox(
            label="Aceptar manualmente (bajo mi responsabilidad)", value=line.manual_override,
            visible=False, on_change=lambda e, ln=line: self._on_line_override(ln, e.control.value),
        )
        buttons: list[ft.Control] = [
            origin,
            ft.TextButton("Restaurar original", on_click=lambda e, ln=line: self._on_restore(ln)),
        ]
        if line.role == "bullet":
            buttons.append(ft.IconButton(
                icon=ft.Icons.DELETE_OUTLINE, tooltip="Quitar esta línea del CV",
                on_click=lambda e, ln=line: self._on_delete_line(ln),
            ))
        buttons.append(override)
        self.line_widgets[line.uid] = {"field": field, "issues": issues, "override": override}
        return ft.Column([field, ft.Row(buttons, spacing=6, wrap=True), issues], spacing=0)

    def _on_line_change(self, line: Line, value: str) -> None:
        line.text = (value or "").strip()

    def _on_line_override(self, line: Line, value: bool) -> None:
        line.manual_override = bool(value)
        self._revalidate(update=True)

    def _on_restore(self, line: Line) -> None:
        restore_original(line)
        widget = self.line_widgets.get(line.uid, {})
        if "field" in widget:
            widget["field"].value = line.text
            widget["override"].value = False
        self._revalidate(update=True)

    def _on_delete_line(self, line: Line) -> None:
        assert self.result is not None
        self.result.cv.lines = [ln for ln in self.result.cv.lines if ln.uid != line.uid]
        self._rebuild_cv_list()
        self._revalidate(update=True)

    # ---- carta ----

    def _on_letter_change(self, e: ft.ControlEvent) -> None:
        if self.result is None:
            return
        self.result.letter.body = (self.letter_field.value or "").strip()
        self._update_letter_counter()
        self.page.update()

    def _on_letter_blur(self, e: ft.ControlEvent) -> None:
        self._revalidate(update=True)

    def _on_letter_override(self, e: ft.ControlEvent) -> None:
        if self.result is not None:
            self.result.letter.manual_override = bool(self.letter_override.value)
            self._revalidate(update=True)

    def _update_letter_counter(self) -> None:
        if self.result is None:
            return
        limit = self.settings.generation.letter_max_words
        words = word_count(self.result.letter.body)
        self.letter_counter.value = f"{words} de {limit} palabras como máximo"
        self.letter_counter.color = RED if words > limit else GREY

    # ---- validación en vivo ----

    def _revalidate(self, update: bool = False) -> None:
        """Vuelve a validar CV y carta y repinta el estado de cada línea."""
        if self.result is None or self.index is None:
            return
        r = self.result
        r.cv_validation = validate_cv(r.cv, self.index)
        r.letter_validation = validate_letter(
            r.letter, self.index, r.job_text, r.analysis.company,
            self.settings.generation.letter_max_words,
        )
        self._paint_cv(r.cv, r.cv_validation)
        self._paint_letter(r.letter, r.letter_validation)

        blocking = len(blocking_issues(r.cv, r.cv_validation)) + len(
            letter_blocking_issues(r.letter, r.letter_validation))
        warnings = len(r.cv_validation.warnings) + len(r.letter_validation.warnings)
        if blocking:
            self.review_status.value = (
                f"{blocking} problema(s) bloquean la exportación. Corrige lo marcado en rojo, "
                "restaura el original o acéptalo manualmente."
            )
            self.review_status.color = RED
        else:
            self.review_status.value = (
                f"Validación superada: ninguna invención detectada. {warnings} aviso(s)."
            )
            self.review_status.color = GREEN
        self.export_button.disabled = bool(blocking)
        self.report_view.value = render_report_md(
            r.analysis, r.report, r.cv_validation, r.letter_validation, r.usage, r.url)
        if update:
            self.page.update()

    def _paint_cv(self, cv: TailoredCV, validation: ValidationReport) -> None:
        for line in cv.lines:
            widget = self.line_widgets.get(line.uid)
            if not widget:
                continue
            issues = validation.for_line(line.uid)
            errors = [i for i in issues if i.severity == "error"]
            widget["issues"].controls = [
                ft.Text(("ERROR: " if i.severity == "error" else "Aviso: ") + i.message,
                        size=11, color=RED if i.severity == "error" else AMBER, selectable=True)
                for i in issues
            ]
            if "field" in widget:
                widget["field"].border_color = RED if errors else (AMBER if issues else None)
                widget["field"].border_width = 2 if errors else 1
                widget["override"].visible = bool(errors)
        notes = [i.message for i in validation.issues if i.line_uid is None]
        self.cv_notes.value = "\n".join(f"Aviso: {n}" for n in notes)

    def _paint_letter(self, letter: Letter, validation: ValidationReport) -> None:
        self._update_letter_counter()
        self.letter_issues.controls = [
            ft.Text(("ERROR: " if i.severity == "error" else "Aviso: ") + i.message,
                    size=12, color=RED if i.severity == "error" else AMBER, selectable=True)
            for i in validation.issues
        ]
        has_errors = bool(validation.errors)
        self.letter_field.border_color = RED if has_errors else (
            AMBER if validation.issues else None)
        self.letter_override.visible = has_errors

    # ---- guardar y exportar ----

    def _on_save(self, e: ft.ControlEvent) -> None:
        if self.result is None or self.app_id is None or self.history is None:
            return
        try:
            self.history.save_documents(self.app_id, self.result.cv, self.result.letter)
            self._snack("Cambios guardados en el historial.")
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_export(self, e: ft.ControlEvent) -> None:
        if self.result is None or self.index is None:
            return
        r = self.result
        try:
            paths = export_documents(
                out_root=self.settings.resolve(self.settings.paths.output_dir),
                index=self.index, analysis=r.analysis, report=r.report, cv=r.cv,
                letter=r.letter, job_text=r.job_text,
                max_letter_words=self.settings.generation.letter_max_words,
                usage=r.usage, url=r.url, app_id=self.app_id,
            )
            self.export_dir = paths["cv_pdf"].parent
            if self.history is not None and self.app_id is not None:
                self.history.save_documents(self.app_id, r.cv, r.letter)
                self.history.set_export_dir(self.app_id, str(self.export_dir))
            self.folder_button.visible = True
            self._snack(f"Exportado en {self.export_dir}")
            self.page.update()
        except ExportBlockedError as exc:
            self._revalidate(update=True)
            self._dialog("Exportación bloqueada", exc.user_message, exc.detail)
        except PermissionError:
            self._dialog("No se pudo escribir el PDF",
                         "El archivo está abierto en otro programa. Ciérralo y vuelve a exportar.")
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_open_folder(self, e: ft.ControlEvent) -> None:
        if self.export_dir is not None:
            open_folder(self.export_dir)

    # =============================================================== HISTORIAL

    def _build_history_tab(self) -> ft.Control:
        options = [ft.dropdown.Option(key="todos", text="Todos los estados")]
        options += [ft.dropdown.Option(key=s, text=STATUS_LABELS[s]) for s in STATUSES]
        self.history_filter = ft.Dropdown(
            label="Filtrar por estado", value="todos", options=options, width=240,
            on_change=lambda e: self._refresh_history(update=True),
        )
        self.history_list = ft.ListView(expand=True, spacing=8, padding=8)
        return ft.Container(
            padding=8,
            content=ft.Column([self.history_filter, self.history_list], expand=True),
        )

    def _refresh_history(self, update: bool = False) -> None:
        if self.history is None:
            return
        selected = self.history_filter.value
        status = None if selected in (None, "todos") else selected
        try:
            records = self.history.list_applications(status)
        except Exception as exc:  # noqa: BLE001
            log.exception("No se pudo leer el historial")
            self.history_list.controls = [ft.Text(f"No se pudo leer el historial: {exc}", color=RED)]
            return
        if not records:
            self.history_list.controls = [ft.Text("No hay ofertas en el historial.", color=GREY)]
        else:
            self.history_list.controls = [self._history_card(r) for r in records]
        if update:
            self.page.update()

    def _history_card(self, record: ApplicationRecord) -> ft.Control:
        status = ft.Dropdown(
            value=record.status, width=190,
            options=[ft.dropdown.Option(key=s, text=STATUS_LABELS[s]) for s in STATUSES],
            on_change=lambda e, rid=record.id: self._on_status_change(rid, e.control.value),
        )
        notes = ft.TextField(
            label="Notas", value=record.notes, multiline=True, min_lines=1, max_lines=4,
            text_size=12, dense=True,
            on_blur=lambda e, rid=record.id: self._on_notes_change(rid, e.control.value),
        )
        date = record.created_at.replace("T", " ")[:16]
        meta = f"{date}  |  Encaje {record.fit_score}/100  |  " + (
            "español" if record.language == "es" else "inglés")
        if record.url:
            meta += f"  |  {record.url}"
        return ft.Card(content=ft.Container(padding=10, content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [ft.Text(f"{record.title} - {record.company}",
                                     weight=ft.FontWeight.BOLD, size=14),
                             ft.Text(meta, size=11, color=GREY, selectable=True)],
                            expand=True, spacing=2),
                        status,
                        ft.OutlinedButton("Abrir", on_click=lambda e, rid=record.id: self._on_open_record(rid)),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, tooltip="Eliminar del historial",
                                      on_click=lambda e, rid=record.id: self._on_delete_record(rid)),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                notes,
            ], spacing=6)))

    def _on_status_change(self, record_id: int, status: str) -> None:
        try:
            assert self.history is not None
            self.history.set_status(record_id, status)
            self._snack(f"Estado actualizado: {STATUS_LABELS.get(status, status)}.")
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_notes_change(self, record_id: int, notes: str) -> None:
        try:
            assert self.history is not None
            self.history.set_notes(record_id, notes or "")
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_open_record(self, record_id: int) -> None:
        if self.history is None or self.index is None:
            return
        try:
            record = self.history.get(record_id)
            if record is None:
                return
            result = ProcessResult(
                job_text=record.job_text, url=record.url, analysis=record.analysis,
                report=record.report, cv=record.cv, cv_validation=ValidationReport(),
                letter=record.letter, letter_validation=ValidationReport(), usage=record.usage,
            )
            self._open_result(result, record.id, record.export_dir)
            self.tabs.selected_index = 1
            self.page.update()
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_delete_record(self, record_id: int) -> None:
        def confirm(e: ft.ControlEvent) -> None:
            self.page.close(dialog)
            try:
                assert self.history is not None
                self.history.delete(record_id)
                if self.app_id == record_id:
                    self.app_id = None
                    self.save_button.disabled = True
                self._refresh_history(update=True)
            except Exception as exc:  # noqa: BLE001
                self._show_error(exc)

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Eliminar del historial"),
            content=ft.Text("Se borrará el registro de esta oferta. Los PDF ya exportados "
                            "no se eliminan."),
        )
        dialog.actions = [
            ft.TextButton("Cancelar", on_click=lambda e: self.page.close(dialog)),
            ft.TextButton("Eliminar", on_click=confirm),
        ]
        self.page.open(dialog)

    # =========================================================== CONFIGURACIÓN

    def _build_settings_tab(self) -> ft.Control:
        s = self.settings
        self.provider_dd = ft.Dropdown(
            label="Proveedor del modelo", value=s.provider, width=360,
            options=[ft.dropdown.Option(key="anthropic", text="API de Anthropic (de pago)"),
                     ft.dropdown.Option(key="ollama", text="Ollama local (sin coste)")],
        )
        self.anthropic_model = ft.TextField(label="Modelo de Anthropic", value=s.anthropic.model, width=360)
        self.anthropic_env = ft.TextField(label="Variable de entorno con la clave",
                                          value=s.anthropic.api_key_env, width=360)
        self.price_in = ft.TextField(label="USD por millón de tokens de entrada",
                                     value=str(s.anthropic.price_input_per_mtok), width=360)
        self.price_out = ft.TextField(label="USD por millón de tokens de salida",
                                      value=str(s.anthropic.price_output_per_mtok), width=360)
        self.ollama_host = ft.TextField(label="Servidor de Ollama", value=s.ollama.host, width=360)
        self.ollama_model = ft.TextField(label="Modelo de Ollama", value=s.ollama.model, width=360)
        self.master_info = ft.Text(self._master_summary(), size=12, selectable=True)
        return ft.Container(padding=12, content=ft.Column(
            [
                ft.Text("Modelo de lenguaje", size=15, weight=ft.FontWeight.BOLD),
                self.provider_dd,
                self.anthropic_model, self.anthropic_env,
                ft.Text("La clave nunca se escribe en disco: solo se lee de la variable de "
                        "entorno al generar.", size=12, color=GREY),
                self.price_in, self.price_out,
                self.ollama_host, self.ollama_model,
                ft.FilledButton("Guardar configuración", icon=ft.Icons.SAVE,
                                on_click=self._on_save_settings),
                ft.Divider(),
                ft.Text("CV maestro", size=15, weight=ft.FontWeight.BOLD),
                self.master_info,
                ft.OutlinedButton("Recargar CV maestro", icon=ft.Icons.REFRESH,
                                  on_click=self._on_reload_master),
            ],
            scroll=ft.ScrollMode.AUTO, expand=True, spacing=10))

    def _master_summary(self) -> str:
        path = self.settings.resolve(self.settings.paths.master_cv)
        if self.index is None:
            return f"{path}\nNo se ha podido cargar. Revisa el mensaje de error de la parte superior."
        try:
            pending = path.read_text(encoding="utf-8").count("# REVISAR")
        except OSError:
            pending = 0
        m = self.index.master
        text = (f"{path}\n{len(self.index.elements)} elementos con identificador: "
                f"{len(m.experience)} puestos, {len(m.projects)} proyectos, "
                f"{len(m.education)} titulaciones, {len(m.certifications)} certificaciones.")
        if pending:
            text += f"\nQuedan {pending} marcas «# REVISAR» pendientes en el archivo."
        return text

    def _on_save_settings(self, e: ft.ControlEvent) -> None:
        try:
            data = self.settings.model_dump()
            data["provider"] = self.provider_dd.value
            data["anthropic"]["model"] = (self.anthropic_model.value or "").strip()
            data["anthropic"]["api_key_env"] = (self.anthropic_env.value or "").strip()
            data["anthropic"]["price_input_per_mtok"] = float(
                (self.price_in.value or "0").replace(",", "."))
            data["anthropic"]["price_output_per_mtok"] = float(
                (self.price_out.value or "0").replace(",", "."))
            data["ollama"]["host"] = (self.ollama_host.value or "").strip()
            data["ollama"]["model"] = (self.ollama_model.value or "").strip()
            self.settings = Settings.model_validate(data)
            save_settings(self.settings, DEFAULT_CONFIG_PATH)
            self.provider_text.value = self._provider_summary()
            self._snack("Configuración guardada.")
            self.page.update()
        except ValueError as exc:
            self._dialog("Configuración no válida",
                         "Revisa los valores: los precios deben ser números y los nombres "
                         "no pueden quedar vacíos.", str(exc))
        except Exception as exc:  # noqa: BLE001
            self._show_error(exc)

    def _on_reload_master(self, e: ft.ControlEvent) -> None:
        try:
            self.index = load_index(self.settings.resolve(self.settings.paths.master_cv))
            self.banner.visible = False
            self._snack("CV maestro recargado correctamente.")
            self._revalidate()
        except AppError as exc:
            self.index = None
            self.banner.content = ft.Text(exc.user_message, color=ft.Colors.WHITE, selectable=True)
            self.banner.visible = True
        self.master_info.value = self._master_summary()
        self.page.update()


def main(page: ft.Page) -> None:
    CVTailorApp(page)


def run() -> None:
    ft.app(target=main)
