#!/usr/bin/env bash
# =============================================================================
# Prépare le serveur (Ubuntu/Debian/Raspberry Pi OS) : K3s mono-nœud + kubeconfig distant.
# À exécuter SUR le serveur, avec sudo :  sudo bash infra/k3s/install-k3s.sh
# Pré-requis conseillés : 4 vCPU, 16 Go de RAM (3 nœuds Cassandra à 2-2,5 Go), 40 Go de disque.
# Raspberry Pi 5 (8 Go) : passer par infra/k3s/prepare-rpi.sh, puis déployer l'overlay rpi.
# =============================================================================
set -euo pipefail

PUBLIC_IP="${PUBLIC_IP:-$(hostname -I | awk '{print $1}')}"
K3S_VERSION="${K3S_VERSION:-v1.31.4+k3s1}"

echo "==> Installation de K3s ${K3S_VERSION} (IP annoncée : ${PUBLIC_IP})"
# - Traefik (ingress) et local-path-provisioner (PVC) sont fournis par défaut
# - kubeconfig lisible uniquement par root (copie pour l'administration à distance plus bas)
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="$K3S_VERSION" sh -s - server \
  --tls-san "$PUBLIC_IP" \
  --write-kubeconfig-mode 600

echo "==> Attente du nœud"
until kubectl get nodes 2>/dev/null | grep -q " Ready"; do sleep 3; done
kubectl get nodes -o wide
kubectl get storageclass

echo "==> Paramètres noyau recommandés pour Cassandra"
cat >/etc/sysctl.d/99-cassandra.conf <<SYSCTL
vm.max_map_count = 1048575
vm.swappiness = 1
SYSCTL
sysctl --system >/dev/null

# kubeconfig pointant sur l'IP du serveur (et non 127.0.0.1) pour un poste d'administration
OUT="${KUBECONFIG_OUT:-/root/k3s-remote.yaml}"
sed "s/127.0.0.1/${PUBLIC_IP}/" /etc/rancher/k3s/k3s.yaml > "$OUT"
chmod 600 "$OUT"
echo
echo "kubeconfig distant : $OUT"
echo "  → pour kubectl depuis un poste d'administration (ou secret GitHub KUBECONFIG) — ne JAMAIS le versionner."
echo "Ports à ouvrir : 6443 (API K8s, réseau d'administration uniquement), 80/443 (dashboard),"
echo "                 30300 (Grafana), 30090 (Prometheus, idéalement restreint)."
