# Agente Automatizado de Postulaciones Laborales con IA

Sistema automatizado de ingesta, deduplicación, evaluación honesta de vacantes laborales con **Gemini API** (salida JSON estructurada con Pydantic), generación de CV en PDF de **1 página exacta compatible con filtros ATS** y flujo **Human-in-the-Loop (HITL)** vía **Gmail API** y **Telegram Bot**.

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
                           | 3. CV PDF ATS 1 pág. (WeasyPrint)  |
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
* **CV PDF optimizado para filtros ATS (1 página exacta):** Plantilla Jinja2 + WeasyPrint en columna única lineal (sin tablas de maquetación, barras laterales, imágenes, iconos SVG ni emojis), tipografía estándar parseable (`Liberation Sans` / `DejaVu Sans`), encabezados ATS estándar en español y ajuste automático de densidad para garantizar exactamente **1 página**.
* **Human-in-the-Loop (HITL) seguro:** Si la vacante tiene correo directo, crea un **borrador** en Gmail API sin enviarlo automáticamente; envía el resumen, guía de entrevista, canal detectado y el PDF adjunto a Telegram con botones interactivos para aprobar o descartar.
* **Arquitectura Ultra-Liviana ($0/mes):** Evita Redis/Celery usando PostgreSQL 16 Alpine como almacenamiento transaccional de estados y `FastAPI` + `uvicorn` (~2 contenedores en total).
* **Seguridad y Privacidad por defecto:** `.env`, llaves SSH (`*.pem`, `*.key`, `id_ed25519*`), credenciales OAuth (`storage/credentials/`), PDFs generados y `data/perfil_maestro.json` real están bloqueados en `.gitignore`.

---

## Stack Tecnológico

* **Backend & API:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
* **Base de Datos:** PostgreSQL 16 Alpine (`jobs`, `job_evaluations`, `job_deliverables`, `notification_logs`)
* **IA Evaluadora:** Google Gemini API (`google-genai`, `gemini-3.5-flash-lite` con `response_schema`)
* **Generación PDF ATS:** Jinja2 + WeasyPrint + Pango/Liberation Sans (verificación dura de 1 página)
* **Canales e Integraciones:** Gmail API OAuth2 (`google-api-python-client`), Telegram Bot API (`httpx`), `BeautifulSoup4`
* **Infraestructura:** Docker, Docker Compose, GitHub Actions *(Fase 3)*, OCI Always Free `ARM64` *(Fase 3)*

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

3. **(Opcional para Gmail API) Autorizar OAuth2 en local:**
   * Habilita **Gmail API** en tu proyecto de Google Cloud Console y descarga tus credenciales OAuth Desktop en `storage/credentials/client_secret.json`.
   * Ejecuta en tu entorno local para generar `storage/credentials/token.json` (imprime la URL en consola si estás en WSL2):
     ```bash
     PYTHONPATH=. .venv/bin/python scripts/auth_gmail.py
     ```

4. **Verificar salud y explorar la API interactiva:**
   * Healthcheck: `http://localhost:8080/health`
   * Swagger UI: `http://localhost:8080/docs`

### Endpoints Disponibles

| Método | Ruta | Descripción |
| :--- | :--- | :--- |
| `GET` | `/health` | Verifica disponibilidad del servicio y conexión a PostgreSQL. |
| `GET` | `/api/v1/jobs` | Lista vacantes ingeridas (filtrable por `status`) con evaluación y entregables. |
| `POST` | `/api/v1/jobs/evaluate-one` | Ingiere, deduplica por URL canónica SHA-256 y evalúa una oferta con Gemini. |
| `POST` | `/api/v1/jobs/{job_id}/deliverables` | Genera CV PDF ATS de 1 pág., carta, borrador Gmail (si aplica) y notifica a Telegram. |
| `POST` | `/api/v1/jobs/{job_id}/approve` | Confirmación HITL para enviar el borrador en Gmail o marcar como postulado. |
| `POST` | `/api/v1/collect/portals` | Recolecta ofertas de portales bolivianos y deduplica en PostgreSQL. |
| `POST` | `/api/v1/collect/gmail` | Lee alertas de empleo de LinkedIn desde Gmail API sin scraping directo. |
| `POST` | `/api/v1/telegram/poll-approvals` | Procesa aprobaciones/descartes desde los botones inline de Telegram. |

---

## Pruebas y Calidad de Código

```bash
# Linter en entorno local
.venv/bin/ruff check .

# Suite completa (incluyendo renderizado real PDF WeasyPrint en contenedor)
docker-compose run --rm --no-deps --user root -v "$PWD/tests:/app/tests:ro" app sh -c "pip install -q pytest && pytest -v"
```

---

## Roadmap del Proyecto

* [x] **Fase 0:** Estructura base, `.gitignore` blindado, licencia MIT y plantillas de configuración.
* [x] **Fase 1:** MVP Local — FastAPI, PostgreSQL 16 + Alembic, deduplicación SHA-256, detección de canal, evaluador Gemini JSON y guardrails de honestidad.
* [x] **Fase 2:** CV PDF ATS de 1 página exacta (4 enfoques con WeasyPrint), integración Gmail API OAuth2 (alertas LinkedIn + borradores MIME) y bot de Telegram HITL.
* [ ] **Fase 3:** Build Docker multi-arquitectura (`linux/arm64`), CI en GitHub Actions y despliegue en Oracle Cloud Always Free (`sa-santiago-1`).

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
