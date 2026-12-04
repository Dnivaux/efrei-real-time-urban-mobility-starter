#!/usr/bin/env bash
# =============================================================================
# Retour arrière des composants applicatifs (API, ETL, dashboard).
#   scripts/rollback.sh --list           # historique des révisions (change-cause = tag + commit)
#   scripts/rollback.sh                  # revient à la révision précédente
#   scripts/rollback.sh --to-tag 1.0.41-a1b2c3d4   # revient à une version précise (recommandé)
#   scripts/rollback.sh 4                # revient à la révision 4 de chaque Deployment
#   APPS="mobility-api" scripts/rollback.sh   # un seul composant
# Les bases (PostgreSQL, Cassandra) ne sont pas concernées : schémas rétro-compatibles.
# =============================================================================
set -euo pipefail
NS="${NAMESPACE:-mobility}"
read -r -a APPS <<<"${APPS:-mobility-api mobility-etl mobility-frontend}"

if [[ "${1:-}" == "--list" ]]; then
  for app in "${APPS[@]}"; do
    echo "== $app"; kubectl -n "$NS" rollout history "deployment/$app"
  done
  exit 0
fi

# Révision dont le motif de déploiement (change-cause) correspond au tag demandé
revision_for_tag() {  # revision_for_tag <deployment> <tag>
  kubectl -n "$NS" rollout history "deployment/$1" \
    | awk -v tag="$2" '$1 ~ /^[0-9]+$/ && $0 ~ ("deploy " tag " ") { rev = $1 } END { print rev }'
}

TO_TAG=""
if [[ "${1:-}" == "--to-tag" ]]; then
  TO_TAG="${2:?Usage : $0 --to-tag <tag>}"
  REVISION=""
else
  REVISION="${1:-}"
fi

for app in "${APPS[@]}"; do
  current=$(kubectl -n "$NS" get "deployment/$app" -o jsonpath='{.spec.template.spec.containers[0].image}')
  echo "==> $app (actuel : $current)"
  if [[ -n "$TO_TAG" ]]; then
    rev="$(revision_for_tag "$app" "$TO_TAG")"
    [[ -n "$rev" ]] || { echo "    version $TO_TAG absente de l'historique de $app"; exit 1; }
    kubectl -n "$NS" rollout undo "deployment/$app" --to-revision="$rev"
  elif [[ -n "$REVISION" ]]; then
    kubectl -n "$NS" rollout undo "deployment/$app" --to-revision="$REVISION"
  else
    kubectl -n "$NS" rollout undo "deployment/$app"
  fi
  kubectl -n "$NS" rollout status "deployment/$app" --timeout=300s
  echo "    → $(kubectl -n "$NS" get "deployment/$app" -o jsonpath='{.spec.template.spec.containers[0].image}')"
done
echo "Rollback terminé. Vérifier : scripts/verify-deployment.sh"
