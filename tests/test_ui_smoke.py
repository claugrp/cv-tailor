"""Prueba de humo de la interfaz, sin abrir ninguna ventana.

Con Flet instalado se construyen los controles reales (y se detecta cualquier
argumento incorrecto); sin Flet se usa un sustituto permisivo, que al menos
ejercita toda la lógica de la interfaz. La página siempre es simulada.
"""

import pytest

import cvtailor.ui.app as ui
from conftest import Stub, bullet


@pytest.fixture()
def app(settings, fake_es, monkeypatch):
    monkeypatch.setattr(ui, "load_settings", lambda: settings)
    monkeypatch.setattr(ui, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(ui, "build_client", lambda s: fake_es)
    application = ui.CVTailorApp(Stub())
    application.history_filter.value = "todos"
    return application


def test_generate_edit_block_and_export(app, job_es, settings):
    assert app.startup_error == "" and app.index is not None
    app._worker(job_es, "https://ejemplo.test/1")
    assert app.result is not None and app.app_id == 1
    assert app.export_button.disabled is False
    assert len(app.history.list_applications()) == 1

    # El usuario introduce una invención: la exportación se bloquea.
    line = bullet(app.result.cv, "exp-nexeus-a1")
    app._on_line_change(line, "Limpieza de datos con Docker.")
    app._revalidate()
    assert app.export_button.disabled is True
    assert app.line_widgets[line.uid]["override"].visible is True
    app._on_export(None)
    assert app.export_dir is None

    # Restaurar el original la desbloquea y se exporta.
    app._on_restore(line)
    assert app.export_button.disabled is False
    app._on_export(None)
    assert app.export_dir is not None and len(list(app.export_dir.glob("*.pdf"))) == 2
    assert app.history.get(1).export_dir == str(app.export_dir)


def test_history_actions_and_reopen(app, job_es):
    app._worker(job_es, "")
    app._on_status_change(1, "postulado")
    app._on_notes_change(1, "Enviada el lunes.")
    record = app.history.get(1)
    assert (record.status, record.notes) == ("postulado", "Enviada el lunes.")
    app.result = None
    app._on_open_record(1)
    assert app.result is not None and app.result.report.score == 78
    app.history_filter.value = "descartado"
    app._refresh_history()
    assert len(app.history_list.controls) == 1  # solo el mensaje "no hay ofertas"


def test_model_errors_are_shown_not_raised(app, monkeypatch):
    def broken(_settings):
        raise ui.AppError("Sin conexión de prueba.")
    monkeypatch.setattr(ui, "build_client", broken)
    app._worker("texto " * 80, "")
    assert app.result is None and app.run_button.disabled is False


def test_remaining_handlers_run_without_errors(app, job_es, tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DEFAULT_CONFIG_PATH", tmp_path / "config.yaml")
    monkeypatch.setattr(ui, "open_folder", lambda path: None)
    app._worker(job_es, "")

    # Carta: editar, superar el límite y aceptarla manualmente.
    app.letter_field.value = "Hola, Datalia Analytics. " + "palabra " * 260
    app._on_letter_change(None)
    app._on_letter_blur(None)
    assert app.export_button.disabled is True and app.letter_override.visible is True
    app.letter_override.value = True
    app._on_letter_override(None)
    assert app.export_button.disabled is False

    # CV: quitar un logro y guardar.
    before = len(app.result.cv.lines)
    app._on_delete_line(bullet(app.result.cv, "exp-nexeus-a3"))
    assert len(app.result.cv.lines) == before - 1
    app._on_save(None)
    assert len(app.history.get(1).cv.lines) == before - 1
    app._on_open_folder(None)

    # Configuración: guardar, valor no válido y recarga del maestro.
    app.provider_dd.value = "ollama"
    app.price_in.value, app.price_out.value = "3,5", "15"
    app.ollama_model.value, app.ollama_host.value = "qwen2.5:7b", "http://localhost:11434"
    app.anthropic_model.value, app.anthropic_env.value = "modelo-x", "ANTHROPIC_API_KEY"
    app._on_save_settings(None)
    assert app.settings.provider == "ollama" and app.settings.anthropic.price_input_per_mtok == 3.5
    assert (tmp_path / "config.yaml").exists()
    app.price_in.value = "gratis"
    app._on_save_settings(None)  # muestra un diálogo; no lanza
    app._on_reload_master(None)
    assert app.index is not None

    # Historial: borrar con confirmación.
    app._on_delete_record(1)
