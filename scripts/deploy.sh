#!/usr/bin/env bash
# =============================================================================
# Déploie une version précise sur Kubernetes, attend la fin des rollouts et
# REVIENT AUTOMATIQUEMENT à la version précédente si un Deployment échoue.
#   DOCKERHUB_NAMESPACE=moncompte scripts/deploy.sh 1.0.42-a1b2c3d4 [prod|local]
# Appelé par le job « Déploiement K3s » de GitHub Actions (runner auto-hébergé sur le Pi).
# =============================================================================
set -euo pipefail

TAG="${1:?Usage : $0 <tag-image> [overlay]}"
OVERLAY="${2:-prod}"
NS="${NAMESPACE:-mobility}"
REGISTRY="${DOCKERHUB_NAMESPACE:?Définir DOCKERHUB_NAMESPACE (compte Docker Hub)}"
COMMIT="${GIT_COMMIT:-$(git rev-parse --short=8 HEAD 2>/dev/null || echo inconnu)}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPS=(mobility-api mobility-etl mobility-frontend)
ROLLOUT_TIMEOUT="${ROLLOUT_TIMEOUT:-300s}"

[[ "$TAG" =~ ^[A-Za-z0-9._-]{1,63}$ ]] || { echo "Tag invalide : $TAG"; exit 1; }
[[ -d "$ROOT/k8s/overlays/$OVERLAY" ]] || { echo "Overlay inconnu : $OVERLAY"; exit 1; }

echo "==> Cluster : $(kubectl config current-context 2>/dev/null || echo '(kubeconfig fourni)')"
kubectl cluster-info >/dev/null

echo "==> Vérification des Secrets (jamais versionnés)"
kubectl get namespace "$NS" >/dev/null 2>&1 || kubectl create namespace "$NS"
for s in mobility-secrets grafana-admin; do
  kubectl -n "$NS" get secret "$s" >/dev/null 2>&1 \
    || { echo "Secret $s absent : lancer scripts/create-k8s-secrets.sh"; exit 1; }
done

# Overlay éphémère : images versionnées + label de version + motif de déploiement
WORK="$(mktemp -d "$ROOT/k8s/overlays/.deploy-XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
cat > "$WORK/kustomization.yaml" <<YAML
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../$OVERLAY
images:
  - { name: mobility-api, newName: $REGISTRY/mobility-api, newTag: "$TAG" }
  - { name: mobility-etl, newName: $REGISTRY/mobility-etl, newTag: "$TAG" }
  - { name: mobility-frontend, newName: $REGISTRY/mobility-frontend, newTag: "$TAG" }
patches:
  - target: { kind: Deployment, labelSelector: "app.kubernetes.io/component in (api,etl,frontend)" }
    patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: ignored
        annotations:
          kubernetes.io/change-cause: "deploy $TAG (commit $COMMIT) $(date -u +%Y-%m-%dT%H:%M:%SZ)"
      spec:
        template:
          metadata:
            labels:
              app.kubernetes.io/version: "$TAG"
YAML

echo "==> Rendu des manifests ($OVERLAY, tag $TAG)"
kubectl kustomize --load-restrictor=LoadRestrictionsNone "$WORK" > "$WORK/rendered.yaml"

# Le Job de schéma est immuable : on le recrée (idempotent, IF NOT EXISTS)
kubectl -n "$NS" delete job cassandra-schema --ignore-not-found >/dev/null

echo "==> Application"
kubectl apply -f "$WORK/rendered.yaml"

echo "==> Attente des bases de données"
kubectl -n "$NS" rollout status statefulset/postgres --timeout=300s
kubectl -n "$NS" rollout status statefulset/cassandra --timeout=1200s
kubectl -n "$NS" wait --for=condition=complete job/cassandra-schema --timeout=900s

echo "==> Attente des applications"
failed=()
for app in "${APPS[@]}"; do
  if ! kubectl -n "$NS" rollout status "deployment/$app" --timeout="$ROLLOUT_TIMEOUT"; then
    failed+=("$app")
  fi
done

if ((${#failed[@]})); then
  echo "!! Échec du rollout : ${failed[*]} — retour automatique à la révision précédente"
  for app in "${failed[@]}"; do
    kubectl -n "$NS" rollout undo "deployment/$app" || true
    kubectl -n "$NS" rollout status "deployment/$app" --timeout=300s || true
  done
  exit 1
fi

echo "==> Version $TAG déployée."
kubectl -n "$NS" get deploy,sts -o wide
