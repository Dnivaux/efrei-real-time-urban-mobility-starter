#!/usr/bin/env bash
# =============================================================================
# Configure SonarQube pour le projet (idempotent) :
#   - projet urban-mobility-intelligence
#   - Quality Gate « Urban Mobility » BLOQUANT et appliqué au projet
#   - webhook vers Jenkins (indispensable à waitForQualityGate)
#   - jeton d'analyse à copier dans infra/ci/.env (SONAR_TOKEN)
# Usage : SONAR_ADMIN_PASSWORD=... ./setup-quality-gate.sh [http://localhost:9000]
# Variables optionnelles :
#   JENKINS_WEBHOOK_URL=""        pas de webhook (ex. SonarQube éphémère de GitHub Actions)
#   TOKEN_OUTPUT_FILE=chemin      écrit le jeton dans ce fichier au lieu de l'afficher
# Le même script configure le SonarQube local (Jenkins) et celui de la CI GitHub Actions.
# =============================================================================
set -euo pipefail

SONAR_URL="${1:-${SONAR_URL:-http://localhost:9000}}"
ADMIN_USER="${SONAR_ADMIN_USER:-admin}"
: "${SONAR_ADMIN_PASSWORD:?Définir SONAR_ADMIN_PASSWORD (mot de passe admin SonarQube)}"
PROJECT_KEY="${SONAR_PROJECT_KEY:-urban-mobility-intelligence}"
GATE="${SONAR_GATE_NAME:-Urban Mobility}"
# Non défini → webhook Jenkins par défaut ; défini à vide → aucun webhook
JENKINS_WEBHOOK="${JENKINS_WEBHOOK_URL-http://jenkins:8080/sonarqube-webhook/}"

api() {  # api METHOD PATH [curl args...]
  local method="$1" path="$2"; shift 2
  curl -fsS -u "${ADMIN_USER}:${SONAR_ADMIN_PASSWORD}" -X "$method" "${SONAR_URL}${path}" "$@"
}

echo "→ Attente de SonarQube (${SONAR_URL})"
until curl -fsS "${SONAR_URL}/api/system/status" | grep -q '"status":"UP"'; do sleep 5; done

echo "→ Projet ${PROJECT_KEY}"
api POST /api/projects/create --data-urlencode "project=${PROJECT_KEY}" \
  --data-urlencode "name=Urban Mobility Intelligence" >/dev/null 2>&1 || echo "  (déjà existant)"

echo "→ Quality Gate « ${GATE} »"
api POST /api/qualitygates/create --data-urlencode "name=${GATE}" >/dev/null 2>&1 || echo "  (déjà existant)"

# Supprime les conditions existantes pour repartir d'un état connu
existing=$(api GET "/api/qualitygates/show" --get --data-urlencode "name=${GATE}" \
  | python3 -c 'import json,sys; print(" ".join(c["id"] for c in json.load(sys.stdin).get("conditions", [])))')
for id in $existing; do api POST /api/qualitygates/delete_condition --data-urlencode "id=${id}" >/dev/null; done

add_condition() {  # metric op error
  api POST /api/qualitygates/create_condition --data-urlencode "gateName=${GATE}" \
    --data-urlencode "metric=$1" --data-urlencode "op=$2" --data-urlencode "error=$3" >/dev/null
  echo "  condition : $1 $2 $3"
}
# Code global : exigences du sujet
add_condition coverage                  LT 80
add_condition duplicated_lines_density  GT 3
add_condition reliability_rating        GT 1   # A requis (aucun bug)
add_condition security_rating           GT 1   # A requis (aucune vulnérabilité)
add_condition sqale_rating              GT 1   # A requis (maintenabilité)
add_condition security_hotspots_reviewed LT 100
# Nouveau code : on n'accepte aucune régression
add_condition new_coverage                  LT 80
add_condition new_duplicated_lines_density  GT 3
add_condition new_violations                GT 0

api POST /api/qualitygates/select --data-urlencode "gateName=${GATE}" \
  --data-urlencode "projectKey=${PROJECT_KEY}" >/dev/null
echo "→ Quality Gate appliqué au projet"

if [[ -n "$JENKINS_WEBHOOK" ]]; then
  echo "→ Webhook Jenkins (${JENKINS_WEBHOOK})"
  if ! api GET /api/webhooks/list | grep -q "\"url\":\"${JENKINS_WEBHOOK}\""; then
    api POST /api/webhooks/create --data-urlencode "name=jenkins" \
      --data-urlencode "url=${JENKINS_WEBHOOK}" >/dev/null
  fi
fi

if [[ "${GENERATE_TOKEN:-true}" == "true" ]]; then
  name="jenkins-$(date +%Y%m%d%H%M%S)"
  token=$(api POST /api/user_tokens/generate --data-urlencode "name=${name}" \
    --data-urlencode "type=GLOBAL_ANALYSIS_TOKEN" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
  if [[ -n "${TOKEN_OUTPUT_FILE:-}" ]]; then
    (umask 077 && printf '%s' "$token" > "$TOKEN_OUTPUT_FILE")
    echo "→ Jeton d'analyse écrit dans ${TOKEN_OUTPUT_FILE}"
  else
    echo
    echo "Jeton d'analyse généré (${name}) — à placer dans infra/ci/.env :"
    echo "  SONAR_TOKEN=${token}"
    echo "puis : docker compose up -d jenkins"
  fi
fi
echo "Configuration SonarQube terminée."
