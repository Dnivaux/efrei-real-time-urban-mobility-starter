#!/usr/bin/env bash
# Vérifie un déploiement Kubernetes : pods, services, endpoints, volumes, topologie
# Cassandra, puis smoke test fonctionnel de l'API et du dashboard (via port-forward).
set -euo pipefail
NS="${NAMESPACE:-mobility}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Pods";        kubectl -n "$NS" get pods -o wide
echo "==> Services";    kubectl -n "$NS" get svc
echo "==> Endpoints";   kubectl -n "$NS" get endpointslices
echo "==> Volumes";     kubectl -n "$NS" get pvc
echo "==> Ingress";     kubectl -n "$NS" get ingress

echo "==> Pods non prêts"
not_ready=$(kubectl -n "$NS" get pods --no-headers \
  | awk '$3 != "Completed" { split($2, r, "/"); if (r[1] != r[2] || $3 != "Running") print $1 " " $2 " " $3 }')
if [[ -n "$not_ready" ]]; then echo "$not_ready"; exit 1; fi
echo "   aucun"

echo "==> Topologie Cassandra (3 nœuds UN attendus)"
kubectl -n "$NS" exec cassandra-0 -c cassandra -- nodetool status mobility
up=$(kubectl -n "$NS" exec cassandra-0 -c cassandra -- nodetool status mobility | grep -c '^UN')
[[ "$up" -eq 3 ]] || { echo "Seulement $up nœud(s) UN"; exit 1; }

echo "==> Smoke test applicatif"
kubectl -n "$NS" port-forward svc/mobility-frontend 18080:80 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for _ in $(seq 1 20); do curl -fsS http://127.0.0.1:18080/healthz >/dev/null 2>&1 && break; sleep 1; done
"$ROOT/scripts/smoke-test.sh" http://127.0.0.1:18080
echo "==> Déploiement vérifié."
