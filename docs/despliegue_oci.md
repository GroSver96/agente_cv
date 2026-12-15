# Guía de Despliegue en Oracle Cloud Infrastructure (Always Free)

Esta guía permite desplegar el **Agente Automatizado de Postulaciones Laborales** con **$0/mes** en `sa-santiago-1`, tanto en **`VM.Standard.E2.1.Micro` (1 GB RAM, `x86_64`)** como en **`VM.Standard.A1.Flex` (`ARM64`)**.

---

## 1. Preparar la VM en OCI

Una vez creada tu instancia Ubuntu (`22.04` o `24.04`) con IP pública asignada:

1. Conéctate por SSH desde WSL2:
   ```bash
   chmod 600 ~/.ssh/oci_agente_cv
   ssh -i ~/.ssh/oci_agente_cv ubuntu@<IP_PUBLICA_OCI>
   ```
2. Clona el repositorio y ejecuta el script de aprovisionamiento (crea **swap de 2 GB**, instala **Docker + Compose v2** y configura **UFW**):
   ```bash
   git clone https://github.com/GroSver96/agente_cv.git
   cd agente_cv
   bash scripts/setup_oci_vm.sh
   ```
3. Cierra y vuelve a abrir tu sesión SSH (`exit` y reconectar) para que el usuario `ubuntu` tome el grupo `docker`.

---

## 2. Transferir Secretos y Perfil Privado desde tu PC (WSL2)

Desde tu terminal local en `/home/grosver/proyectos/agente_cv` (**nunca** subas estos archivos a GitHub):

```bash
scp -i ~/.ssh/oci_agente_cv .env ubuntu@<IP_PUBLICA_OCI>:~/agente_cv/.env
scp -i ~/.ssh/oci_agente_cv data/perfil_maestro.json ubuntu@<IP_PUBLICA_OCI>:~/agente_cv/data/perfil_maestro.json
scp -i ~/.ssh/oci_agente_cv storage/credentials/token.json ubuntu@<IP_PUBLICA_OCI>:~/agente_cv/storage/credentials/token.json
```

> **Importante:** En el `.env` del servidor asegúrate de usar una contraseña fuerte para `POSTGRES_PASSWORD` (y que coincida en `DATABASE_URL`).

---

## 3. Levantar Servicios en Producción

Dentro de la VM en OCI (`~/agente_cv`):

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec -T app alembic upgrade head
```

Verifica salud y scheduler activo:
```bash
curl -sS http://127.0.0.1:8080/health
docker compose -f docker-compose.prod.yml logs --tail=30 app
```

*(Por seguridad, `postgres` no expone ningún puerto hacia afuera y `app` escucha únicamente en `127.0.0.1:8080`; Telegram funciona con conexiones salientes sin necesidad de abrir puertos HTTP).*

---

## 4. Respaldos Automáticos Diarios (Cron)

Programa el respaldo diario de PostgreSQL a las 03:00 AM (retiene los últimos 7 días en `storage/backups/`):

```bash
(crontab -l 2>/dev/null; echo "0 3 * * * /home/ubuntu/agente_cv/scripts/backup_db.sh >> /home/ubuntu/agente_cv/storage/backups/cron.log 2>&1") | crontab -
```
