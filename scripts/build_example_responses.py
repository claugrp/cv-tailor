"""Escribe las respuestas de modelo guardadas de los dos ejemplos.

IMPORTANTE: estas respuestas NO proceden de una llamada a la API. Las redactó
Claude a mano durante el desarrollo, haciendo el papel del modelo, para que los
ejemplos puedan reproducirse sin clave ni conexión. Todo lo que ocurre después
(ensamblado, validación, regeneración, puntuación, PDF) lo ejecuta el código
real de la aplicación. Ver scripts/run_example.py.

En el ejemplo en español la primera respuesta de `tailor_cv` contiene a
propósito una línea que el validador rechaza ("API", que no consta en el
elemento de origen), para mostrar el ciclo rechazo -> regeneración.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "examples"

# ---------------------------------------------------------------------------
# Ejemplo 1 (español): Desarrollador/a Python Junior (Datos)
# ---------------------------------------------------------------------------
ES = {
    "analyze_job": {
        "title": "Desarrollador/a Python Junior (Datos)",
        "company": "Datalia Analytics",
        "language": "es",
        "must_have": [
            "Conocimientos sólidos de Python y de la librería Pandas",
            "Experiencia (profesional, en prácticas o en proyectos propios) en limpieza y análisis de datos",
            "SQL y manejo de alguna base de datos relacional (preferiblemente PostgreSQL)",
            "Control de versiones con Git",
            "Capacidad para documentar el trabajo y comunicarlo a perfiles no técnicos",
        ],
        "nice_to_have": [
            "Experiencia con FastAPI u otro framework web de Python",
            "Docker y nociones de despliegue en la nube (AWS o GCP)",
            "Experiencia con herramientas de visualización (Looker Studio, Power BI)",
            "Tests automatizados con pytest",
            "Formación en Machine Learning",
        ],
        "keywords": ["Python", "Pandas", "SQL", "PostgreSQL", "Git", "FastAPI", "API REST",
                     "Docker", "AWS", "GCP", "Looker Studio", "Power BI", "pytest",
                     "Machine Learning"],
        "seniority": "junior",
        "work_mode": "hybrid",
        "location": "Ciudad",
        "signals": [
            "Contrato indefinido a jornada completa",
            "Salario: 22.000 - 26.000 euros brutos al año",
            "2 días por semana en la oficina de Ciudad",
            "Plan de formación y mentor durante los primeros 6 meses",
        ],
    },
    "match": {
        "matches": [
            {"ref": "M1", "status": "cumple",
             "evidence_ids": ["sk-python", "sk-pandas", "proj-greenmart", "proj-ecoenergy", "edu-curso-python"],
             "justification": "Python y Pandas constan como habilidades y se aplican en dos proyectos de datos; el uso acreditado de Pandas es académico, no profesional."},
            {"ref": "M2", "status": "cumple",
             "evidence_ids": ["exp-nexeus-a1", "proj-greenmart-d1", "proj-ecoenergy-d1"],
             "justification": "Limpieza y análisis exploratorio de datos en las prácticas de Empresa de Datos (ejemplo) y en dos proyectos propios, que la oferta admite expresamente."},
            {"ref": "M3", "status": "parcial",
             "evidence_ids": ["sk-postgresql", "sk-sqlite", "proj-neocare"],
             "justification": "Constan PostgreSQL y SQLite, y PostgreSQL se usó en NeocareHealth, pero SQL no aparece como habilidad ni hay un logro que describa consultas."},
            {"ref": "M4", "status": "cumple",
             "evidence_ids": ["sk-git", "sk-github"],
             "justification": "Git y GitHub figuran entre las herramientas y los proyectos están publicados en GitHub."},
            {"ref": "M5", "status": "cumple",
             "evidence_ids": ["exp-nexeus-a3", "exp-nexeus-a2", "sk-comunicacion"],
             "justification": "Redactó documentación técnica y manuales de despliegue y elaboró informes interactivos en las prácticas."},
            {"ref": "N1", "status": "parcial",
             "evidence_ids": ["sk-fastapi", "proj-neocare", "sk-flask"],
             "justification": "FastAPI se usó en un proyecto académico completo, pero no hay experiencia profesional con frameworks web."},
            {"ref": "N2", "status": "no_consta", "evidence_ids": [],
             "justification": "El CV no menciona Docker, AWS ni GCP; solo despliegues de un proyecto académico en Render y Vercel."},
            {"ref": "N3", "status": "cumple",
             "evidence_ids": ["exp-nexeus-a2", "sk-looker-studio", "proj-ecoenergy"],
             "justification": "Dashboards e informes con Looker Studio en las prácticas y en un proyecto académico. Power BI no consta."},
            {"ref": "N4", "status": "no_consta", "evidence_ids": [],
             "justification": "El CV no menciona pytest ni tests automatizados."},
            {"ref": "N5", "status": "cumple",
             "evidence_ids": ["edu-master-ia", "cert-ibm-ai-fundamentals", "cert-google-ai-professional"],
             "justification": "Máster en Inteligencia Artificial en curso y dos certificaciones de IA."},
        ],
        "suggestions": [
            "Si manejas SQL, añádelo como habilidad explícita en el CV maestro: hoy la palabra no aparece y es un requisito obligatorio que un filtro automático buscará literalmente.",
            "En el logro de limpieza de datos de Empresa de Datos, indica en el campo tech las herramientas que usaste si fueron Python y Pandas: es el núcleo del puesto y ahora mismo solo lo respaldan proyectos académicos.",
            "Docker no consta: contenerizar NeocareHealth o uno de tus proyectos de datos sería una forma breve y demostrable de cubrirlo.",
            "Añade tests con pytest a uno de tus repositorios públicos y refléjalo en la descripción del proyecto.",
        ],
        "overall_comment": "Encaje alto para un puesto junior: los requisitos centrales (Python, Pandas, limpieza de datos, documentación) están respaldados, en parte por prácticas y en parte por proyectos académicos. Los huecos son concretos y acotados: SQL explícito, Docker, nube y tests.",
    },
    "tailor_cv": {
        "summary": {
            "source_ids": ["sum-perfil", "proj-neocare"],
            "text": "Desarrollador Python junior orientado a Ciencia de Datos, con experiencia en prácticas (Empresa de Datos (ejemplo)) en limpieza, análisis y visualización de datos. Autor, como proyecto académico, de una aplicación web full-stack con FastAPI y PostgreSQL. Cursando el Máster en Inteligencia Artificial e Ingeniería del Conocimiento. Cinco años liderando equipos y operaciones logísticas, con enfoque en procesos y resultados.",
        },
        "experience": [
            {"id": "exp-nexeus", "bullets": [
                {"id": "exp-nexeus-a1", "text": "Limpieza y transformación de datos estructurados, y análisis exploratorio para extraer conclusiones."},
                {"id": "exp-nexeus-a2", "text": "Diseño y desarrollo de dashboards e informes interactivos con Looker Studio."},
                {"id": "exp-nexeus-a3", "text": "Redacción de documentación técnica y manuales de despliegue."},
            ]},
            {"id": "exp-semilleros-jefe", "bullets": [
                {"id": "exp-semilleros-jefe-a3", "text": "Liderazgo, formación y coordinación diaria de un equipo multidisciplinar."},
                {"id": "exp-semilleros-jefe-a2", "text": "Control del ciclo de pedidos y evaluación del rendimiento mediante ERP."},
            ]},
            {"id": "exp-garden-segundo", "bullets": [
                {"id": "exp-garden-segundo-a2", "text": "Dirección operativa del centro durante las ausencias del encargado."},
            ]},
        ],
        "projects": [
            {"id": "proj-greenmart", "bullets": [
                {"id": "proj-greenmart-d1", "text": "Limpieza y normalización de un conjunto de 10.400 filas y 11 columnas: duplicados, nulos, valores atípicos y validación del 100 % de los totales."},
            ]},
            {"id": "proj-ecoenergy", "bullets": [
                {"id": "proj-ecoenergy-d1", "text": "Análisis exploratorio que identificó una correlación de 0,89 entre consumo (kWh) y coste, y detección de variables sintéticas en el origen de datos."},
            ]},
            {"id": "proj-neocare", "bullets": [
                # Línea defectuosa a propósito: "API" no consta en el elemento de origen.
                {"id": "proj-neocare-d1", "text": "Aplicación web full-stack con API en FastAPI y base de datos PostgreSQL: roles de usuario, registro de horas, analíticas y registro de auditoría."},
            ]},
        ],
        "education_ids": ["edu-master-ia", "edu-curso-python", "edu-derecho"],
        "certification_ids": ["cert-google-ai-professional", "cert-ibm-ai-fundamentals", "cert-ai-app-building"],
        "skills": [
            {"group_id": "skg-lenguajes", "skill_ids": ["sk-python", "sk-javascript"]},
            {"group_id": "skg-datos", "skill_ids": ["sk-pandas", "sk-numpy", "sk-looker-studio", "sk-matplotlib", "sk-seaborn"]},
            {"group_id": "skg-bases-datos", "skill_ids": ["sk-postgresql", "sk-sqlite"]},
            {"group_id": "skg-backend-web", "skill_ids": ["sk-fastapi", "sk-api-rest", "sk-flask", "sk-jwt", "sk-react"]},
            {"group_id": "skg-herramientas", "skill_ids": ["sk-git", "sk-github", "sk-jupyter", "sk-vscode", "sk-pycharm"]},
            {"group_id": "skg-ia-ml", "skill_ids": ["sk-scikit-learn", "sk-pytorch", "sk-tensorflow"]},
            {"group_id": "skg-blandas", "skill_ids": ["sk-comunicacion", "sk-resolucion-problemas", "sk-liderazgo"]},
        ],
    },
    # L031 es el identificador interno de la línea de NeocareHealth en este CV.
    "fix_lines": {
        "fixes": [
            {"uid": "L031", "text": "Aplicación web full-stack con FastAPI y PostgreSQL: roles de usuario, registro de horas, analíticas y registro de auditoría."},
        ],
    },
    "cover_letter": {
        "greeting": "Hola, equipo de Datalia Analytics:",
        "paragraphs": [
            "Os escribo por la vacante de Desarrollador/a Python Junior (Datos). Me interesa porque el puesto une las dos cosas en las que más he trabajado hasta ahora: preparar datos con Python y convertirlos en informes que otras personas puedan usar. Además, lo hacéis para clientes de retail y de energía, los dos sectores de mis proyectos de datos.",
            "En mis prácticas en Empresa de Datos (ejemplo) me ocupé de la limpieza, transformación y análisis exploratorio de datos estructurados, desarrollé dashboards e informes interactivos con Looker Studio y redacté documentación técnica y manuales de despliegue. En proyectos académicos he trabajado con Python y Pandas: en GreenMart depuré un conjunto de 10.400 filas hasta validar el 100 % de los totales, y en NeocareHealth construí una aplicación web full-stack con FastAPI y PostgreSQL.",
            "Vengo de cinco años liderando equipos y operaciones logísticas, así que estoy acostumbrado a cumplir plazos y a explicar mi trabajo a personas no técnicas. No he trabajado todavía con Docker ni con despliegues en la nube, y es lo siguiente que quiero aprender. Vivo en Ciudad, de modo que el modelo híbrido me encaja. Me gustaría contaros más en una entrevista.",
        ],
        "closing": "Un saludo,",
        "evidence_ids": ["exp-nexeus-a1", "exp-nexeus-a2", "exp-nexeus-a3", "proj-greenmart",
                         "proj-neocare", "sum-perfil"],
    },
}

# ---------------------------------------------------------------------------
# Ejemplo 2 (inglés): Junior Machine Learning Engineer
# ---------------------------------------------------------------------------
EN = {
    "analyze_job": {
        "title": "Junior Machine Learning Engineer",
        "company": "Brightfield AI",
        "language": "en",
        "must_have": [
            "Good Python skills",
            "Hands-on experience with PyTorch or TensorFlow (academic projects are fine)",
            "Understanding of the fundamentals of machine learning and neural networks",
            "Experience with data cleaning and analysis using Pandas and NumPy",
            "Familiarity with Git",
            "Professional working proficiency in English",
        ],
        "nice_to_have": [
            "Experience with computer vision (OpenCV, image classification or object detection)",
            "Experience with Docker",
            "Exposure to MLOps tools such as MLflow or Weights & Biases",
            "Experience deploying models behind an API (FastAPI or similar)",
            "A degree in Computer Science, Mathematics or a related field",
        ],
        "keywords": ["Python", "PyTorch", "TensorFlow", "machine learning", "neural networks",
                     "deep learning", "Pandas", "NumPy", "Git", "computer vision", "OpenCV",
                     "Docker", "MLOps", "MLflow", "Weights & Biases", "FastAPI"],
        "seniority": "junior",
        "work_mode": "remote",
        "location": "Remote (EU time zones)",
        "signals": [
            "Full-time permanent contract",
            "Salary: 28,000 - 34,000 euros gross per year",
            "Two team meetups per year",
            "Learning budget of 1,000 euros per year",
            "Team of 14 people across Spain, Portugal and Germany",
        ],
    },
    "match": {
        "matches": [
            {"ref": "M1", "status": "cumple",
             "evidence_ids": ["sk-python", "edu-curso-python", "proj-greenmart", "proj-ecoenergy"],
             "justification": "Python es el lenguaje principal del CV: curso específico y dos proyectos de datos."},
            {"ref": "M2", "status": "cumple",
             "evidence_ids": ["edu-master-ia-d1", "sk-pytorch", "sk-tensorflow"],
             "justification": "Prácticas con PyTorch y TensorFlow dentro del máster; la oferta acepta expresamente proyectos académicos."},
            {"ref": "M3", "status": "cumple",
             "evidence_ids": ["edu-master-ia", "edu-master-ia-d1", "cert-ibm-ai-fundamentals", "cert-google-ai-professional"],
             "justification": "Máster en IA en curso, con un proyecto de ML de extremo a extremo y una red neuronal, y dos certificaciones de fundamentos."},
            {"ref": "M4", "status": "cumple",
             "evidence_ids": ["proj-greenmart", "exp-nexeus-a1", "sk-pandas", "sk-numpy"],
             "justification": "Limpieza de datos con Pandas en GreenMart y limpieza y análisis en las prácticas. NumPy solo consta como habilidad, sin un proyecto que lo evidencie."},
            {"ref": "M5", "status": "cumple",
             "evidence_ids": ["sk-git", "sk-github"],
             "justification": "Git y GitHub figuran entre las herramientas."},
            {"ref": "M6", "status": "parcial",
             "evidence_ids": ["lang-ingles"],
             "justification": "El CV indica inglés 'Alto', sin nivel MCER ni certificado, y no consta experiencia de trabajo en inglés."},
            {"ref": "N1", "status": "parcial",
             "evidence_ids": ["sk-opencv", "edu-master-ia-d1"],
             "justification": "OpenCV consta como habilidad y el máster incluye IA generativa en visión artificial, pero no hay un proyecto de clasificación o detección."},
            {"ref": "N2", "status": "no_consta", "evidence_ids": [],
             "justification": "El CV no menciona Docker."},
            {"ref": "N3", "status": "no_consta", "evidence_ids": [],
             "justification": "El CV no menciona herramientas de MLOps."},
            {"ref": "N4", "status": "parcial",
             "evidence_ids": ["sk-fastapi", "proj-neocare"],
             "justification": "Ha construido una aplicación con FastAPI, pero no ha desplegado un modelo detrás de una API."},
            {"ref": "N5", "status": "no_consta", "evidence_ids": [],
             "justification": "La titulación universitaria es Derecho, que no es un campo relacionado; el máster no es un grado."},
        ],
        "suggestions": [
            "Concreta tu nivel de inglés con una referencia MCER (B2, C1) o un certificado: el puesto es remoto en un equipo internacional y 'Alto' no le dice nada a un reclutador.",
            "Publica en GitHub uno de los ejercicios del máster con PyTorch (por ejemplo, la red de predicción de abandono) y añádelo como proyecto al CV maestro: hoy tu evidencia de deep learning es solo una línea de formación.",
            "Un proyecto pequeño de clasificación de imágenes con PyTorch y OpenCV cubriría el requisito deseable de visión artificial, que es justo el producto de esta empresa.",
            "Docker y una herramienta de seguimiento de experimentos como MLflow no constan; son incorporables en el propio proyecto anterior.",
        ],
        "overall_comment": "Encaje razonable para un puesto junior que acepta experiencia académica: los seis requisitos obligatorios están cubiertos salvo la acreditación del inglés. La debilidad es que toda la evidencia de deep learning procede de la formación y no hay ningún proyecto de visión artificial publicado.",
    },
    "tailor_cv": {
        "summary": {
            "source_ids": ["sum-perfil", "edu-master-ia-d1"],
            "text": "Junior Python developer focused on Data Science and Artificial Intelligence. Currently completing a Master's in Artificial Intelligence and Knowledge Engineering, with hands-on work in PyTorch, TensorFlow and scikit-learn, including a neural network for customer churn prediction and generative AI in computer vision. Internship experience in data cleaning, analysis and visualisation (Empresa de Datos (ejemplo)), and five years leading teams and logistics operations.",
        },
        "experience": [
            {"id": "exp-nexeus", "bullets": [
                {"id": "exp-nexeus-a1", "text": "Cleaned, transformed and explored structured data to draw conclusions."},
                {"id": "exp-nexeus-a3", "text": "Wrote technical documentation and deployment manuals."},
                {"id": "exp-nexeus-a2", "text": "Designed and developed interactive dashboards and reports with Looker Studio."},
            ]},
            {"id": "exp-semilleros-jefe", "bullets": [
                {"id": "exp-semilleros-jefe-a3", "text": "Led, trained and coordinated a multidisciplinary team on a daily basis."},
                {"id": "exp-semilleros-jefe-a1", "text": "Operational planning of the warehouse and strict compliance with delivery deadlines."},
            ]},
            {"id": "exp-garden-segundo", "bullets": [
                {"id": "exp-garden-segundo-a2", "text": "Operational management of the centre during the manager's absences."},
            ]},
        ],
        "projects": [
            {"id": "proj-greenmart", "bullets": [
                {"id": "proj-greenmart-d1", "text": "Cleaned and normalised a retail dataset of 10,400 rows and 11 columns: duplicates, nulls, outliers and validation of 100% of the totals."},
            ]},
            {"id": "proj-ecoenergy", "bullets": [
                {"id": "proj-ecoenergy-d1", "text": "Exploratory analysis that found a correlation of 0.89 between consumption (kWh) and cost, and detected synthetic variables in the data source."},
            ]},
            {"id": "proj-neocare", "bullets": [
                {"id": "proj-neocare-d1", "text": "Full-stack web application with user roles, time tracking, analytics and an audit log."},
            ]},
        ],
        "education_ids": ["edu-master-ia", "edu-curso-python", "edu-derecho"],
        "certification_ids": ["cert-google-ai-professional", "cert-ibm-ai-fundamentals", "cert-ai-app-building"],
        "skills": [
            {"group_id": "skg-ia-ml", "skill_ids": ["sk-pytorch", "sk-tensorflow", "sk-scikit-learn", "sk-opencv"]},
            {"group_id": "skg-lenguajes", "skill_ids": ["sk-python", "sk-javascript"]},
            {"group_id": "skg-datos", "skill_ids": ["sk-pandas", "sk-numpy", "sk-matplotlib", "sk-seaborn", "sk-looker-studio"]},
            {"group_id": "skg-backend-web", "skill_ids": ["sk-fastapi", "sk-api-rest", "sk-flask"]},
            {"group_id": "skg-herramientas", "skill_ids": ["sk-git", "sk-github", "sk-jupyter", "sk-colab", "sk-vscode", "sk-pycharm"]},
            {"group_id": "skg-bases-datos", "skill_ids": ["sk-postgresql", "sk-sqlite"]},
            {"group_id": "skg-blandas", "skill_ids": ["sk-resolucion-problemas", "sk-comunicacion", "sk-liderazgo"]},
        ],
    },
    "cover_letter": {
        "greeting": "Hello Brightfield AI team,",
        "paragraphs": [
            "I am applying for the Junior Machine Learning Engineer role. What caught my attention is the problem itself: detecting panel defects from drone imagery is a concrete use of computer vision, an area I am studying right now, and I would like my first ML role to be on a product like that.",
            "I am completing a Master's in Artificial Intelligence and Knowledge Engineering, where I work hands-on with PyTorch and TensorFlow: an end-to-end ML project, a neural network for customer churn prediction and generative AI in computer vision. On the data side, during my internship at Empresa de Datos (ejemplo) I cleaned and analysed structured data, and in an academic project I cleaned a retail dataset of 10,400 rows with Pandas, validating 100% of the totals.",
            "Before moving into software I spent five years leading teams and logistics operations, so I am used to deadlines and to explaining my work clearly. I have not used Docker or MLOps tools such as MLflow yet, and my degree is in Law rather than Computer Science. I would rather say so now and show you how I am closing those gaps. I would be glad to talk it through on a call.",
        ],
        "closing": "Best regards,",
        "evidence_ids": ["edu-master-ia", "edu-master-ia-d1", "exp-nexeus-a1", "proj-greenmart",
                         "sum-perfil", "edu-derecho"],
    },
}


def main() -> None:
    for folder, data in (("01_es_python_datos", ES), ("02_en_junior_ml", EN)):
        target = ROOT / folder / "respuestas_modelo"
        target.mkdir(parents=True, exist_ok=True)
        for task, payload in data.items():
            (target / f"{task}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    print("Respuestas de ejemplo escritas en", ROOT)


if __name__ == "__main__":
    main()
