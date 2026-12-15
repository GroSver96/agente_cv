# Agente Automatizado de Postulaciones Laborales con IA

Sistema automatizado de ingesta, evaluación honesta de vacantes, generación de CVs PDF de 1 página y flujo **Human-in-the-Loop (HITL)** vía Telegram y Gmail API, diseñado para operar con **$0/mes** en **Oracle Cloud Infrastructure (OCI) Always Free (`ARM64`)**.

## Arquitectura Objetivo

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

## Seguridad y Privacidad

* El archivo real `data/perfil_maestro.json`, `.env`, llaves SSH (`*.pem`, `*.key`, `id_ed25519*`) y credenciales OAuth (`storage/credentials/`) están bloqueados explícitamente en `.gitignore`.
* El repositorio público solo incluye `.env.example` y `data/perfil_maestro.example.json`.

## Estado del Proyecto

* [x] **Fase 0:** Estructura base, `.gitignore` blindado, licencia MIT y plantillas de configuración.
* [ ] **Fase 1:** MVP Local (FastAPI + PostgreSQL + Deduplicación + Evaluador Gemini + Guardrails).
* [ ] **Fase 2:** Generación de CV PDF (1 página exacta) + Gmail API + Telegram Bot HITL.
* [ ] **Fase 3:** Build Docker `linux/arm64`, CI/CD y despliegue en OCI Always Free (`sa-santiago-1`).
