# Agente Automatizado de Postulaciones Laborales con IA

Sistema automatizado de ingesta, deduplicación, evaluación honesta de vacantes laborales con **Gemini API** (salida JSON estructurada con Pydantic), generación de CV en PDF de 1 página exacta y flujo **Human-in-the-Loop (HITL)** vía **Gmail API** y **Telegram Bot**.

Diseñado con presupuesto **$0/mes** para ejecutarse de forma modular y liviana (~250–300 MB RAM) en **Oracle Cloud Infrastructure (OCI) Always Free (`ARM64` / `VM.Standard.A1.Flex`)** y pruebas locales en WSL2 + Docker.

---

## Arquitectura del Flujo

```text
[Alertas Gmail API]   [Portales: Trabajópolis / Trabajito / Trabajando.com.bo]
         \                                      /
          v                                    v
   +----------------------------------------------------+
   | 1. Ingesta & Deduplicación SHA-256 (PostgreSQL 16) |
   +----------------------------------------------------+
                             |
                             v
   +----------------------------------------------------+
   | 2. Evaluador IA (Gemini JSON/Pydantic + Guardrails)|
   +----------------------------------------------------+
              | <= 70%                     | > 70%
              v                            v
       [Descartada]        +------------------------------------+
                           | 3. CV PDF 1 pág (Jinja2/WeasyPrint)|
                           |    + Carta + Guía + Canal          |
                           +------------------------------------+
                                            |
                                            v
                           +------------------------------------+
                           | 4. Borrador Gmail + Telegram HITL  |
                           +------------------------------------+
```

---

## Principios de Diseño e Ingeniería

* **Evaluación estrictamente honesta (`guardrails.py`):** Contrasta cada vacante contra un perfil maestro verificado (`data/perfil_maestro.json`), penaliza automáticamente vacantes que exijan stacks no manejados en producción o seniority alto, y bloquea entidades o tecnologías no autorizadas antes de generar cualquier entregable.
* **Arquitectura Ultra-Liviana ($0/mes):** Evita Redis/Celery usando PostgreSQL 16 Alpine como almacenamiento transaccional de estados y `FastAPI` + `uvicorn` (~2 contenedores en total).
* **Detección inteligente de canal:** Identifica automáticamente si la postulación es por correo directo, Evaluar, Yondur, Google Forms, código QR o portal interno.
* **Seguridad y Privacidad por defecto:** `.env`, llaves SSH (`*.pem`, `*.key`, `id_ed25519*`), credenciales OAuth (`storage/credentials/`), PDFs generados y `data/perfil_maestro.json` real están bloqueados en `.gitignore`. El repositorio público solo incluye `.env.example` y `data/perfil_maestro.example.json`.

---

## Stack Tecnológico

* **Backend & API:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
* **Base de Datos:** PostgreSQL 16 Alpine (`jobs`, `job_evaluations`, `job_deliverables`, `notification_logs`)
* **IA Evaluadora:** Google Gemini API (`google-genai`, `gemini-3.5-flash-lite` con `response_schema`)
* **Recolección HTTP:** `httpx` + `BeautifulSoup4`
* **Infraestructura:** Docker, Docker Compose, GitHub Actions *(Fase 3)*, OCI Always Free `ARM64` *(Fase 3)*
* **Próximas fases:** Jinja2 + WeasyPrint (PDF 1 pág.), Gmail API (OAuth2), Telegram Bot API HITL

---

## Inicio Rápido en Local (WSL2 / Linux + Docker)

1. **Clonar el repositorio y preparar variables:**
   ```bash
   git clone https://github.com/GroSver96/agente_cv.git
   cd agente_cv
   cp .env.example .env
   cp data/perfil_maestro.example.json data/perfil_maestro.json
   ```
   Completa `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` dentro de `.env`, y ajusta tus datos verificados en `data/perfil_maestro.json`.

2. **Levantar PostgreSQL + FastAPI y aplicar migraciones:**
   ```bash
   docker-compose up -d --build
   docker-compose exec -T app alembic upgrade head
   ```

3. **Verificar salud y explorar la API interactiva:**
   * Healthcheck: `http://localhost:8080/health`
   * Swagger UI: `http://localhost:8080/docs`

### Endpoints Disponibles (Fase 1)

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/health` | Verifica disponibilidad del servicio y conexión a PostgreSQL. |
| `GET` | `/api/v1/jobs` | Lista vacantes ingeridas (filtrable por `status`) con su evaluación IA. |
| `POST` | `/api/v1/jobs/evaluate-one` | Ingiere, deduplica por URL canónica SHA-256 y evalúa una oferta con Gemini. |
| `POST` | `/api/v1/collect/portals` | Ejecuta recolección liviana en portales configurados y deduplica en BD. |

---

## Pruebas y Calidad de Código

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
.venv/bin/ruff check .
```

---

## Roadmap del Proyecto

* [x] **Fase 0:** Estructura base, `.gitignore` blindado, licencia MIT y plantillas de configuración.
* [x] **Fase 1:** MVP Local — FastAPI, PostgreSQL 16 + Alembic, deduplicación SHA-256, detección de canal, evaluador Gemini JSON y guardrails de honestidad (`9/9` tests en verde).
* [ ] **Fase 2:** Generación de CV PDF (1 página exacta con WeasyPrint), lectura de alertas LinkedIn y borradores en Gmail API, y bot de Telegram HITL.
* [ ] **Fase 3:** Build Docker multi-arquitectura (`linux/arm64`), CI en GitHub Actions y despliegue en Oracle Cloud Always Free (`sa-santiago-1`).

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
