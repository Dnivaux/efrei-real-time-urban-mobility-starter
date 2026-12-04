#!/usr/bin/env bash
# Crée (une seule fois) les Secrets Kubernetes avec des mots de passe aléatoires.
# Les valeurs ne sont ni affichées ni écrites sur disque. Idempotent.
#   scripts/create-k8s-secrets.sh            # namespace mobility
#   kubectl -n mobility get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d
set -euo pipefail
NS="${NAMESPACE:-mobility}"

kubectl get namespace "$NS" >/dev/null 2>&1 || kubectl create namespace "$NS"

rand() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "${1:-24}"; }

if kubectl -n "$NS" get secret mobility-secrets >/dev/null 2>&1; then
  echo "Secret mobility-secrets déjà présent (conservé)."
else
  kubectl -n "$NS" create secret generic mobility-secrets \
    --from-literal=POSTGRES_USER=mobility \
    --from-literal=POSTGRES_PASSWORD="$(rand 32)" >/dev/null
  echo "Secret mobility-secrets créé."
fi

if kubectl -n "$NS" get secret grafana-admin >/dev/null 2>&1; then
  echo "Secret grafana-admin déjà présent (conservé)."
else
  kubectl -n "$NS" create secret generic grafana-admin \
    --from-literal=admin-user=admin \
    --from-literal=admin-password="$(rand 20)" >/dev/null
  echo "Secret grafana-admin créé (mot de passe : voir l'en-tête de ce script)."
fi
