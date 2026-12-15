# Agente Automatizado de Postulaciones Laborales con IA

[![CI - Calidad, Pruebas y Docker Build](https://github.com/GroSver96/agente_cv/actions/workflows/ci.yml/badge.svg)](https://github.com/GroSver96/agente_cv/actions/workflows/ci.yml)

Sistema automatizado de ingesta, deduplicación, evaluación honesta de vacantes laborales con **Gemini API** (salida JSON estructurada con Pydantic), generación de CV en PDF de **1 página exacta compatible con filtros ATS** y flujo **Human-in-the-Loop (HITL)** vía **Gmail API** y **Telegram Bot**.

Diseñado con presupuesto **$0/mes** para ejecutarse de forma modular y liviana (~250–380 MB RAM) en **Oracle Cloud Infrastructure (OCI) Always Free (`VM.Standard.E2.1.Micro` o `VM.Standard.A1.Flex` ARM64)** y desarrollo local en WSL2 + Docker.

---

## Arquitectura del Flujo

```mermaid
flowchart TD
    A["Alertas LinkedIn (Gmail API)"] --> C["1. Ingesta y Deduplicación SHA-256 (PostgreSQL 16)"]
    B["Portales: Trabajópolis / Trabajito / Trabajando.com.bo"] --> C
    C --> D["2. Evaluador IA (Gemini JSON/Pydantic + Guardrails)"]
    D -->|"Viabilidad <= 70%"| E["Descartada (Auditoría de brechas)"]
    D -->|"Viabilidad > 70%"| F["3. CV PDF ATS 1 pág. (WeasyPrint) + Carta + Guía"]
    F -->|"Correo directo"| G["Borrador MIME en Gmail API"]
    F -->|"Portal / Formulario / QR"| H["Canal externo detectado"]
    G --> I["4. Alerta Telegram + PDF + Botones HITL"]
    H --> I
    I -->|"Aprobación humana"| J["Envío de borrador Gmail / Confirmación"]
```

---

## Principios de Diseño e Ingeniería

* **Evaluación estrictamente honesta (`guardrails.py`):** Contrasta cada vacante contra un perfil maestro verificado (`data/perfil_maestro.json`), penaliza automáticamente vacantes que exijan stacks no manejados en producción o seniority alto, y bloquea entidades o tecnologías no autorizadas antes de generar cualquier entregable.
* **CV PDF optimizado para filtros ATS (1 página exacta):** Plantilla Jinja2 + WeasyPrint en columna única lineal (sin tablas de maquetación, barras laterales, imágenes, iconos SVG ni emojis), tipografía estándar parseable (`Liberation Sans` / `DejaVu Sans`), encabezados ATS estándar en español y ajuste automático de densidad para garantizar exactamente **1 página**.
* **Human-in-the-Loop (HITL) seguro:** Si la vacante tiene correo directo, crea un **borrador** en Gmail API sin enviarlo automáticamente; envía el resumen, guía de entrevista, canal detectado y el PDF adjunto a Telegram con botones interactivos para aprobar o descartar.
* **Autonomía sin Redis ni Celery ($0/mes):** Incluye un `SchedulerManager` `asyncio` liviano integrado en FastAPI (`SCHEDULER_ENABLED=true` en producción) más PostgreSQL 16 Alpine como almacenamiento transaccional de estados (~2 contenedores en total).
* **Seguridad y Privacidad por defecto:** `.env`, llaves SSH (`*.pem`, `*.key`, `id_ed25519*`), credenciales OAuth (`storage/credentials/`), respaldos (`storage/backups/`), PDFs generados y `data/perfil_maestro.json` real están bloqueados en `.gitignore`.

---

## Stack Tecnológico

* **Backend & API:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `asyncio` Scheduler
* **Base de Datos:** PostgreSQL 16 Alpine (`jobs`, `job_evaluations`, `job_deliverables`, `notification_logs`)
* **IA Evaluadora:** Google Gemini API (`google-genai`, `gemini-3.5-flash-lite` con `response_schema`)
* **Generación PDF ATS:** Jinja2 + WeasyPrint + Pango/Liberation Sans (verificación dura de 1 página)
* **Canales e Integraciones:** Gmail API OAuth2 (`google-api-python-client`), Telegram Bot API (`httpx`), `BeautifulSoup4`
* **Infraestructura & CI/CD:** Docker, Docker Compose (`dev` y `prod`), GitHub Actions CI, OCI Always Free (`E2.1.Micro` / `A1.Flex`)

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
| `POST` | `/api/v1/pipeline/run-cycle` | Ejecuta manualmente un ciclo completo de recolección, evaluación y notificación. |

---

## Despliegue y Operación en Producción (OCI Always Free)

* **Despliegue inicial:** Consulta [docs/despliegue_oci.md](docs/despliegue_oci.md) para aprovisionar la VM (`scripts/setup_oci_vm.sh`), levantar `docker-compose.prod.yml` y programar respaldos diarios con `scripts/backup_db.sh`.
* **Operación diaria y consultas SQL:** Consulta [docs/operacion_oci.md](docs/operacion_oci.md) para inspeccionar vacantes en PostgreSQL, revisar logs, lanzar ciclos manuales o restaurar respaldos.

---

## Pruebas y Calidad de Código

```bash
# Linter en entorno local
.venv/bin/ruff check .

# Suite completa (18 tests incluyendo renderizado real PDF WeasyPrint en contenedor)
docker-compose run --rm --no-deps --user root -v "$PWD/tests:/app/tests:ro" app sh -c "pip install -q pytest && pytest -v"
```

---

## Roadmap del Proyecto

* [x] **Fase 0:** Estructura base, `.gitignore` blindado, licencia MIT y plantillas de configuración.
* [x] **Fase 1:** MVP Local — FastAPI, PostgreSQL 16 + Alembic, deduplicación SHA-256, detección de canal, evaluador Gemini JSON y guardrails de honestidad.
* [x] **Fase 2:** CV PDF ATS de 1 página exacta (4 enfoques con WeasyPrint), integración Gmail API OAuth2 (alertas LinkedIn + borradores MIME) y bot de Telegram HITL.
* [x] **Fase 3 (Código & CI):** Scheduler autónomo liviano (con fallback automático ante `503`), `docker-compose.prod.yml`, scripts de setup/backup OCI y pipeline CI en GitHub Actions.
* [x] **Despliegue OCI:** En ejecución continua 24/7 sobre `VM.Standard.E2.1.Micro` (`sa-santiago-1`, $0/mes) con swap de 2 GB y backups diarios.

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
