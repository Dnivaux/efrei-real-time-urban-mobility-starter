#!/usr/bin/env bash
# =============================================================================
# Prépare un Raspberry Pi 5 (Raspberry Pi OS Lite 64 bits ou Ubuntu Server arm64)
# à recevoir K3s, puis lance infra/k3s/install-k3s.sh.
# À exécuter SUR le Pi, avec sudo :  sudo bash infra/k3s/prepare-rpi.sh
#
#  1. active le contrôleur cgroup « memory » (désactivé par défaut sur Raspberry Pi OS,
#     sans lui K3s refuse de démarrer et les limites mémoire des pods ne s'appliquent pas) ;
#  2. passe sur le noyau à pages de 4 Ko (le noyau Pi 5 par défaut utilise des pages de
#     16 Ko, que certaines bibliothèques natives des images arm64 ne supportent pas) ;
#  3. vérifie que les données ne sont pas sur la carte SD (Cassandra y serait lent et l'userait).
# Si un redémarrage est nécessaire, le script s'arrête : le relancer après le reboot.
# =============================================================================
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo"; exit 1; }
[[ "$(uname -m)" == "aarch64" ]] || { echo "Système 64 bits (aarch64) requis, trouvé : $(uname -m)"; exit 1; }

MODEL="$(tr -d '\0' </proc/device-tree/model 2>/dev/null || echo inconnu)"
MEM_GB="$(awk '/MemTotal/ {printf "%.1f", $2/1024/1024}' /proc/meminfo)"
echo "==> Matériel : ${MODEL} — ${MEM_GB} Go de RAM"

BOOT=/boot/firmware
[[ -f "$BOOT/cmdline.txt" ]] || BOOT=/boot
CMDLINE="$BOOT/cmdline.txt"
CONFIG="$BOOT/config.txt"
[[ -f "$CMDLINE" && -f "$CONFIG" ]] || { echo "cmdline.txt / config.txt introuvables dans $BOOT"; exit 1; }

REBOOT=0

echo "==> cgroup memory"
if [[ -f /sys/fs/cgroup/cgroup.controllers ]] && grep -qw memory /sys/fs/cgroup/cgroup.controllers; then
  echo "    déjà actif"
else
  # cmdline.txt doit rester sur UNE seule ligne
  if ! grep -qw "cgroup_enable=memory" "$CMDLINE"; then
    cp "$CMDLINE" "$CMDLINE.bak"
    sed -i '1 s/$/ cgroup_memory=1 cgroup_enable=memory/' "$CMDLINE"
  fi
  echo "    activé dans $CMDLINE (sauvegarde : $CMDLINE.bak)"
  REBOOT=1
fi

echo "==> Taille de page du noyau"
PAGESIZE="$(getconf PAGESIZE)"
if [[ "$PAGESIZE" == "4096" ]]; then
  echo "    4 Ko : OK"
else
  if ! grep -qE '^\s*kernel=kernel8\.img' "$CONFIG"; then
    cp "$CONFIG" "$CONFIG.bak"
    printf '\n[all]\n# Pages de 4 Ko (compatibilité des images arm64 : Cassandra, PostgreSQL…)\nkernel=kernel8.img\n' >>"$CONFIG"
  fi
  echo "    ${PAGESIZE} octets → kernel8.img (4 Ko) configuré dans $CONFIG"
  REBOOT=1
fi

echo "==> Stockage"
ROOT_DEV="$(findmnt -n -o SOURCE /)"
if [[ "$ROOT_DEV" == /dev/mmcblk* ]]; then
  echo "    !! Le système est sur la carte SD ($ROOT_DEV)."
  echo "       Recommandé : démarrer sur un SSD (NVMe via HAT ou USB 3) — les PVC K3s"
  echo "       (/var/lib/rancher/k3s/storage) hébergent Cassandra, PostgreSQL et Prometheus."
  [[ "${ALLOW_SD:-0}" == "1" ]] || { echo "       Relancer avec ALLOW_SD=1 pour continuer quand même."; exit 1; }
else
  echo "    $ROOT_DEV : OK"
fi
df -h / | tail -1 | awk '{print "    espace libre : " $4 " (≈ 25 Go nécessaires : 3×4 Go Cassandra, 5 Go Postgres, 5 Go Prometheus, images)"}'

if ((REBOOT)); then
  echo
  echo "Redémarrage nécessaire : sudo reboot, puis relancer ce script."
  exit 0
fi

echo "==> Installation de K3s"
exec bash "$(dirname "$0")/install-k3s.sh"
