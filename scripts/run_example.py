"""Modo de demostración: procesa las ofertas de ejemplo sin clave ni conexión.

Uso:
    python scripts/run_example.py                 # todos los ejemplos
    python scripts/run_example.py 01_es_python_datos

El modelo se sustituye por las respuestas guardadas en
examples/<ejemplo>/respuestas_modelo/ (redactadas a mano; ver
scripts/build_example_responses.py). El resto es el flujo real: ensamblado,
validador anti-invención, regeneración, puntuación y exportación a PDF.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cvtailor.config import Settings  # noqa: E402
from cvtailor.export import export_documents  # noqa: E402
from cvtailor.llm import FakeLLM  # noqa: E402
from cvtailor.master import load_index  # noqa: E402
from cvtailor.pipeline import ProcessResult, process_offer  # noqa: E402


def traceability_md(result: ProcessResult) -> str:
    """Tabla línea a línea: de qué elemento del CV maestro procede cada una."""
    out = ["# Trazabilidad del CV generado", "",
           "Cada línea del CV con su tipo y los identificadores del CV maestro de los que procede.",
           "", "| Línea | Tipo | Origen | Texto |", "|---|---|---|---|"]
    kinds = {"fixed": "dato fijo", "rewritten": "reformulada", "label": "título de sección"}
    for line in result.cv.lines:
        text = line.text.replace("|", "\\|")
        out.append(f"| {line.uid} | {kinds[line.mode]} | {', '.join(line.source_ids)} | {text} |")
    out.append("")
    return "\n".join(out)


def run(example_dir: Path) -> None:
    settings = Settings()
    index = load_index(ROOT / "cv_master.yaml")
    client = FakeLLM.from_directory(example_dir / "respuestas_modelo")
    job_text = (example_dir / "oferta.txt").read_text(encoding="utf-8")

    result = process_offer(job_text, "", index, client, settings, progress=print)
    out_dir = example_dir / "resultado"
    paths = export_documents(
        out_root=out_dir, index=index, analysis=result.analysis, report=result.report,
        cv=result.cv, letter=result.letter, job_text=result.job_text,
        max_letter_words=settings.generation.letter_max_words, usage=result.usage,
    )
    folder = paths["cv_pdf"].parent
    (folder / "trazabilidad_cv.md").write_text(traceability_md(result), encoding="utf-8")

    print(f"\n{example_dir.name}: encaje {result.report.score}/100")
    print(f"  Llamadas al modelo: {result.usage.calls} "
          f"({', '.join(f'{k} x{v['calls']}' for k, v in result.usage.by_task.items())})")
    print(f"  CV: {len(result.cv_validation.errors)} errores, "
          f"{len(result.cv_validation.warnings)} avisos")
    print(f"  Carta: {len(result.letter_validation.errors)} errores, "
          f"{len(result.letter_validation.warnings)} avisos")
    for issue in result.cv_validation.issues + result.letter_validation.issues:
        print(f"    [{issue.severity}] {issue.line_uid}: {issue.message}")
    print(f"  Archivos en: {folder}\n")


def main() -> None:
    examples = ROOT / "examples"
    names = sys.argv[1:] or sorted(p.name for p in examples.iterdir() if p.is_dir())
    for name in names:
        run(examples / name)


if __name__ == "__main__":
    main()
