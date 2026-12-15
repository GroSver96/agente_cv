#!/usr/bin/env bash
# Script de aprovisionamiento inicial para VM Ubuntu (22.04/24.04) en OCI Always Free
# Compatible con arquitectura x86_64 (VM.Standard.E2.1.Micro) y ARM64 (VM.Standard.A1.Flex).
set -euo pipefail

echo "=== 1. Actualizando paquetes base ==="
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg ufw

echo "=== 2. Configurando Swap de 2 GB (esencial en E2.1.Micro de 1 GB RAM) ==="
if ! swapon --show | grep -q '/swapfile'; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  echo "Swap de 2 GB activado."
else
  echo "Swap ya activo."
fi

echo "=== 3. Instalando Docker Engine y Docker Compose v2 ==="
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
  sudo systemctl enable --now docker
else
  echo "Docker ya instalado."
fi

echo "=== 4. Configurando firewall UFW (solo SSH permitido) ==="
sudo ufw allow OpenSSH
sudo ufw --force enable

echo "=== Listo. Cierra y vuelve a abrir tu sesión SSH para aplicar el grupo docker ==="
