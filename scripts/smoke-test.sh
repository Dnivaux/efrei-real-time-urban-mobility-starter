#!/usr/bin/env bash
# Smoke test de bout en bout à travers le frontend (nginx → API → bases).
#   scripts/smoke-test.sh http://localhost:8080
set -euo pipefail
BASE="${1:-http://localhost:8080}"
fail=0

check() {  # check <libellé> <chemin> <motif attendu>
  local body
  if body=$(curl -fsS --max-time 15 "$BASE$2") && grep -q "$3" <<<"$body"; then
    printf '  ✔ %-34s %s\n' "$1" "$2"
  else
    printf '  ✘ %-34s %s\n' "$1" "$2"; fail=1
  fi
}

echo "Smoke test sur $BASE"
check "Dashboard (HTML)"            /                        "<div id=\"root\">"
check "Santé nginx"                 /healthz                 "ok"
check "Santé API"                   /api/health              '"status"'
check "Dépendances (readiness)"     /api/health/ready        '"postgres"'
check "KPIs flotte"                 /api/kpis                '"total_vehicles"'
check "Véhicules batterie < 20 %"   "/api/vehicles?battery_max=20&limit=5" '"items"'
check "Dernière ingestion"          /api/ingestion/latest    '"status"'
check "Historique flotte (Cassandra)" "/api/history/fleet?hours=24" '"source"'
exit $fail
