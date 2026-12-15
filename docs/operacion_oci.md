# Comandos de Operación y Monitoreo en Producción (OCI)

Guía rápida de comandos diarios para consultar vacantes, revisar logs, lanzar ciclos manuales y administrar respaldos dentro de la VM (`~/agente_cv`).

---

## 1. Consultar Vacantes y Puntajes en PostgreSQL

### Últimas 15 vacantes evaluadas
```bash
docker compose -f docker-compose.prod.yml exec -T postgres psql -U agente_cv -d agente_cv -c "SELECT j.title, j.status, e.viability_score FROM jobs j LEFT JOIN job_evaluations e ON e.job_id = j.id ORDER BY j.discovered_at DESC LIMIT 15;"
```

### Ver vacantes viables (> 70%) con canal y estado de borrador
```bash
docker compose -f docker-compose.prod.yml exec -T postgres psql -U agente_cv -d agente_cv -c "SELECT j.company, j.title, e.viability_score, j.application_channel, j.status FROM jobs j JOIN job_evaluations e ON e.job_id = j.id WHERE e.is_viable = true ORDER BY j.discovered_at DESC;"
```

### Conteo resumen por estado
```bash
docker compose -f docker-compose.prod.yml exec -T postgres psql -U agente_cv -d agente_cv -c "SELECT status, COUNT(*) FROM jobs GROUP BY status ORDER BY COUNT(*) DESC;"
```

---

## 2. Logs, Salud y Recursos

```bash
# Estado de contenedores y healthchecks
docker compose -f docker-compose.prod.yml ps

# Logs recientes de la aplicación
docker compose -f docker-compose.prod.yml logs --tail=50 app

# Consumo actual de RAM y Swap
free -h

# Healthcheck HTTP interno
curl -sS http://127.0.0.1:8080/health
```

---

## 3. Ejecución Manual y Actualización de Código

```bash
# Lanzar manualmente un ciclo completo (Gmail + portales + evaluación + Telegram)
curl -sS -X POST http://127.0.0.1:8080/api/v1/pipeline/run-cycle

# Actualizar versión desde GitHub y reconstruir
git pull origin main
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec -T app alembic upgrade head
```

---

## 4. Respaldos y Restauración de PostgreSQL

```bash
# Ejecutar respaldo manual inmediato
bash ~/agente_cv/scripts/backup_db.sh

# Listar respaldos guardados
ls -lh ~/agente_cv/storage/backups/

# Restaurar un respaldo específico (reemplaza el nombre del archivo)
gunzip -c ~/agente_cv/storage/backups/agente_cv_YYYYMMDD_HHMMSS.sql.gz | docker compose -f docker-compose.prod.yml exec -T postgres psql -U agente_cv -d agente_cv
```
