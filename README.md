# CV Tailor

Aplicación de escritorio en Python que adapta un CV maestro a una oferta concreta **sin inventar contenido**. A partir del texto de una oferta genera:

- un CV adaptado en PDF, en español o inglés según la oferta;
- una carta de presentación breve;
- un informe de encaje con evidencias y huecos.

La idea central es la trazabilidad: el modelo solo puede seleccionar, reordenar y reformular elementos que ya existen en `cv_master.yaml`. Un validador determinista comprueba las líneas generadas y bloquea la exportación si detecta datos, tecnologías o cifras que no constan en la fuente.

> Estado: proyecto personal en desarrollo. No accede a portales de empleo, no hace scraping y no envía candidaturas; la revisión y el envío son manuales.

## Qué demuestra

- Python con modelos Pydantic y validación de salidas estructuradas de un LLM.
- Integración con API de Anthropic y con Ollama en local, intercambiables por configuración.
- Plantillas Jinja2, generación de PDF con ReportLab e interfaz de escritorio con Flet.
- Historial local en SQLite, registro de tokens/coste estimado y tests con pytest sin red ni modelo real (respuestas simuladas en `examples/`).

## Instalación

Requiere Python 3.11 o superior.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Sin configurar ningún modelo, la demostración con respuestas guardadas es:

```bash
python scripts/run_example.py
```

## Configuración

En `config.yaml` se elige el proveedor (`anthropic` u `ollama`). La clave de Anthropic **no se guarda en el repositorio**: se lee de la variable de entorno indicada en `api_key_env` (por defecto `ANTHROPIC_API_KEY`).

Con Ollama no hace falta clave; basta tener el servidor local en marcha y el modelo descargado. Los precios por millón de tokens de `config.yaml` son orientativos y solo sirven para estimar el coste: compruébalos en la página oficial del proveedor.

## El CV maestro

`cv_master.yaml` es la única fuente de verdad. **La versión incluida en este repositorio lleva datos de ejemplo anonimizados** (contacto, empresas e instituciones ficticios): sustitúyelos por los tuyos en local y no subas tu CV real a un repositorio público.

Cada elemento tiene un `id` único; los textos admiten versión `es`/`en`, y el campo `tech` declara qué tecnologías demuestra cada elemento, para que el validador no atribuya una herramienta a una experiencia donde no consta.

## Estructura

```text
main.py                 arranque
config.yaml             proveedor, modelo y rutas
cv_master.yaml          CV maestro (ejemplo anonimizado)
cvtailor/               modelos, validador, pipeline, clientes LLM, UI
examples/               ofertas y respuestas simuladas ES/EN
tests/                  tests pytest sin red
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Limitaciones

- La calidad de la reformulación depende del modelo elegido; con modelos locales pequeños habrá más rechazos del validador y reintentos.
- El coste mostrado es una estimación a partir de los tokens informados por la API y los precios configurados.
- El PDF busca compatibilidad ATS con un formato sencillo; no sustituye revisar el resultado antes de enviarlo.
