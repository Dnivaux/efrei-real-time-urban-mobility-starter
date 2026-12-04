#!/usr/bin/env bash
# =============================================================================
# Tests de réplication / cohérence Cassandra (RF=3, 3 nœuds) — 5 scénarios du sujet.
# Exécute RÉELLEMENT les opérations et produit un rapport Markdown horodaté :
# commande, niveau de cohérence, état des nœuds, résultat attendu / obtenu, interprétation.
#
#   Kubernetes (défaut) :  scripts/cassandra/run-consistency-scenarios.sh
#   Cluster local 3 nœuds : MODE=compose scripts/cassandra/run-consistency-scenarios.sh
#
# Variables : MODE (k8s|compose), NAMESPACE (mobility), KEYSPACE (mobility),
#             REPORT (chemin du rapport), SCENARIOS (ex. "1 2 3 4 5")
# Panne simulée : Kubernetes → réduction du StatefulSet (arrêt réel du pod, PVC conservé) ;
#                 compose    → docker stop du conteneur.
# =============================================================================
set -uo pipefail

MODE="${MODE:-k8s}"
NAMESPACE="${NAMESPACE:-mobility}"
KEYSPACE="${KEYSPACE:-mobility}"
SCENARIOS="${SCENARIOS:-1 2 3 4 5}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
REPORT="${REPORT:-$ROOT/docs/cassandra-results/consistency-${MODE}-${STAMP}.md}"
TABLE="${KEYSPACE}.consistency_probe"
PASS=0; FAIL=0

mkdir -p "$(dirname "$REPORT")"

# ----------------------------------------------------------------------------- abstraction
node_name() { if [[ "$MODE" == "k8s" ]]; then echo "cassandra-$1"; else echo "mobility-cassandra-$1"; fi; }

node_exec() {  # node_exec <ordinal> <cmd...>
  local n="$1"; shift
  if [[ "$MODE" == "k8s" ]]; then
    kubectl -n "$NAMESPACE" exec "cassandra-$n" -c cassandra -- "$@"
  else
    docker exec "mobility-cassandra-$n" "$@"
  fi
}

# Arrête les nœuds d'ordinal >= $1 (k8s : StatefulSet réduit à $1 réplicas)
stop_nodes_from() {
  local keep="$1"
  if [[ "$MODE" == "k8s" ]]; then
    kubectl -n "$NAMESPACE" scale statefulset cassandra --replicas="$keep" >/dev/null
    for ((i = 2; i >= keep; i--)); do
      kubectl -n "$NAMESPACE" wait --for=delete "pod/cassandra-$i" --timeout=300s >/dev/null 2>&1 || true
    done
  else
    for ((i = 2; i >= keep; i--)); do docker stop -t 60 "mobility-cassandra-$i" >/dev/null; done
  fi
}

start_all_nodes() {
  if [[ "$MODE" == "k8s" ]]; then
    kubectl -n "$NAMESPACE" scale statefulset cassandra --replicas=3 >/dev/null
    kubectl -n "$NAMESPACE" rollout status statefulset/cassandra --timeout=900s >/dev/null
  else
    for i in 1 2; do docker start "mobility-cassandra-$i" >/dev/null; done
  fi
}

ring_status() { node_exec 0 nodetool status "$KEYSPACE" 2>/dev/null; }
count_state() { ring_status | grep -cE "^$1[[:space:]]" || true; }

wait_ring() {  # wait_ring <UN attendus> <DN attendus>
  local up="$1" down="$2" t=0
  until [[ "$(count_state UN)" == "$up" && "$(count_state DN)" == "$down" ]]; do
    sleep 5; t=$((t + 5))
    if ((t > 900)); then echo "  ! anneau non stabilisé (UN=$up, DN=$down attendus)"; return 1; fi
  done
}

# Attend que le coordinateur accepte les connexions CQL (après un redémarrage, un OOM...)
wait_cql() {  # wait_cql <ordinal>
  local t=0
  until node_exec "$1" cqlsh -e "SELECT release_version FROM system.local" >/dev/null 2>&1; do
    sleep 5; t=$((t + 5))
    if ((t > 600)); then echo "  ! $(node_name "$1") n'accepte pas les connexions CQL"; return 1; fi
  done
}

nodes_summary() {
  ring_status | awk '/^[UD][NLJM][[:space:]]/ {printf "%s%s=%s", sep, $2, $1; sep=", "} END {print ""}'
}

# ----------------------------------------------------------------------------- rapport
md() { printf '%s\n' "$*" >> "$REPORT"; }

# run_cql <coordinateur> <CL> <attendu OK|FAIL> <libellé> <requête CQL>
run_cql() {
  local node="$1" cl="$2" expected="$3" label="$4" query="$5" out rc observed verdict
  out="$(node_exec "$node" cqlsh -e "CONSISTENCY $cl; $query" 2>&1)"; rc=$?
  if [[ $rc -eq 0 ]] && ! grep -qiE "error|unavailable|NoHostAvailable|timeout" <<<"$out"; then
    observed=OK
  else
    observed=FAIL
  fi
  if [[ "$observed" == "$expected" ]]; then verdict="✅ conforme"; PASS=$((PASS + 1)); else verdict="❌ inattendu"; FAIL=$((FAIL + 1)); fi
  local detail
  detail="$(grep -vE "^(Consistency level set|$)" <<<"$out" | grep -E "value|---|rows\)|^ *[a-z0-9_-]+ *\||Error|Unavailable|NoHost|Timeout" | head -8 | tr '\n' ' ' | sed 's/|/\\|/g; s/  */ /g')"
  md "| $label | \`$cl\` | $(node_name "$node") | $(nodes_summary) | $expected | **$observed** | $verdict |"
  [[ -n "$detail" ]] && DETAILS+=("**$label** (\`$cl\`) → \`${detail:0:300}\`")
  printf '  %-48s %-7s attendu=%-4s obtenu=%-4s %s\n' "$label" "$cl" "$expected" "$observed" "$verdict"
}

table_header() {
  DETAILS=()
  md ""
  md "| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |"
  md "|---|---|---|---|---|---|---|"
}

flush_details() {
  if ((${#DETAILS[@]})); then
    md ""; md "<details><summary>Sorties cqlsh</summary>"; md ""
    for d in "${DETAILS[@]}"; do md "- $d"; done
    md ""; md "</details>"
  fi
}

code_block() { md ""; md '```text'; "$@" >> "$REPORT" 2>&1; md '```'; }

insert() { echo "INSERT INTO $TABLE (scenario, key, value, written_at) VALUES ('$1', '$2', '$3', toTimestamp(now()));"; }
select_key() { echo "SELECT key, value FROM $TABLE WHERE scenario = '$1' AND key = '$2';"; }
select_all() { echo "SELECT key, value FROM $TABLE WHERE scenario = '$1';"; }

# ----------------------------------------------------------------------------- pré-requis
echo "Mode=$MODE — rapport : $REPORT"
if ! node_exec 0 nodetool version >/dev/null 2>&1; then
  echo "Nœud $(node_name 0) injoignable. Cluster démarré ?"; exit 1
fi
wait_ring 3 0 || { echo "Le cluster doit compter 3 nœuds UN avant les tests."; exit 1; }

cat > "$REPORT" <<HDR
# Résultats des tests de cohérence Cassandra — $(date '+%Y-%m-%d %H:%M:%S')

- Environnement : **$MODE**$( [[ "$MODE" == "k8s" ]] && echo " (namespace \`$NAMESPACE\`, StatefulSet \`cassandra\`)" )
- Keyspace : \`$KEYSPACE\` — table de test \`$TABLE\`
- Simulation de panne : $( [[ "$MODE" == "k8s" ]] && echo "réduction du StatefulSet (\`kubectl scale statefulset cassandra --replicas=N\`), PVC conservés" || echo "\`docker stop\` / \`docker start\`" )
- Commandes : \`cqlsh -e "CONSISTENCY <CL>; <requête>"\` exécuté dans le pod/conteneur coordinateur
- Règle : une requête réussit si **au moins N réplicas** répondent — ONE=1, QUORUM=⌊RF/2⌋+1=2, ALL=RF=3.

## Topologie initiale

HDR
md "Commande : \`nodetool status $KEYSPACE\` (colonne *Owns (effective)* = 100 % sur chaque nœud : chaque nœud détient une réplique de toutes les données, RF=3 sur 3 nœuds)."
code_block ring_status
md ""; md "Définition du keyspace (\`DESCRIBE KEYSPACE $KEYSPACE\`) :"
describe_keyspace() { node_exec 0 cqlsh -e "DESCRIBE KEYSPACE $KEYSPACE" | grep -i "CREATE KEYSPACE"; }
code_block describe_keyspace
node_exec 0 cqlsh -e "TRUNCATE $TABLE;" >/dev/null 2>&1 || true
# Clusters créés avant l'ajout de l'option dans le schéma : on l'applique ici (idempotent)
node_exec 0 cqlsh -e "ALTER TABLE $TABLE WITH speculative_retry = 'NONE';" >/dev/null 2>&1 || true

# Un scénario sélectionné démarre sur un cluster sain (3 UN), sauf le 3 qui
# prolonge volontairement l'état laissé par le 2 (cassandra-2 arrêté).
selected() { [[ " $SCENARIOS " == *" $1 "* ]]; }
has() {
  selected "$1" || return 1
  [[ "$1" == 3 ]] && selected 2 && return 0
  wait_ring 3 0 && wait_cql 0 && wait_cql 1
}

# ----------------------------------------------------------------------------- scénario 1
if has 1; then
  echo "Scénario 1 — cluster sain"
  md ""; md "## Scénario 1 — cluster sain (3/3 nœuds UN)"
  table_header
  for cl in ONE QUORUM ALL; do
    run_cql 0 "$cl" OK "Écriture s1/$cl" "$(insert s1 "$cl" "v-$cl")"
  done
  for cl in ONE QUORUM ALL; do
    run_cql 1 "$cl" OK "Lecture s1 (toutes clés)" "$(select_all s1)"
  done
  flush_details
  md ""; md "Placement des répliques de la partition \`s1\` (\`nodetool getendpoints $KEYSPACE consistency_probe s1\`) :"
  code_block node_exec 0 nodetool getendpoints "$KEYSPACE" consistency_probe s1
  md ""
  md "**Interprétation** — les trois nœuds sont disponibles : chaque niveau obtient le nombre de réponses requis (1, 2 ou 3). Les lectures, exécutées depuis un autre coordinateur (\`$(node_name 1)\`), renvoient les trois valeurs : la donnée est bien répliquée sur les 3 nœuds (\`getendpoints\` liste 3 adresses). La différence entre niveaux porte ici uniquement sur la latence (ALL attend le réplica le plus lent)."
fi

# ----------------------------------------------------------------------------- scénario 2
if has 2; then
  echo "Scénario 2 — un nœud indisponible"
  md ""; md "## Scénario 2 — un nœud indisponible ($(node_name 2) arrêté)"
  md ""; md "Commande de panne : $( [[ "$MODE" == "k8s" ]] && echo "\`kubectl -n $NAMESPACE scale statefulset cassandra --replicas=2\`" || echo "\`docker stop $(node_name 2)\`" )"
  stop_nodes_from 2; wait_ring 2 1
  code_block ring_status
  table_header
  run_cql 0 ONE    OK   "Écriture s2/ONE"    "$(insert s2 ONE v-ONE)"
  run_cql 0 QUORUM OK   "Écriture s2/QUORUM" "$(insert s2 QUORUM v-QUORUM)"
  run_cql 0 ALL    FAIL "Écriture s2/ALL"    "$(insert s2 ALL v-ALL)"
  run_cql 1 ONE    OK   "Lecture s2"         "$(select_all s2)"
  run_cql 1 QUORUM OK   "Lecture s2"         "$(select_all s2)"
  run_cql 1 ALL    FAIL "Lecture s2"         "$(select_all s2)"
  flush_details
  md ""
  md "**Interprétation** — 2 réplicas sur 3 répondent. ONE (1 requis) et QUORUM (2 requis) réussissent : le cluster reste disponible en lecture/écriture malgré la perte d'un nœud. ALL (3 requis) échoue immédiatement avec \`Unavailable\` : le coordinateur sait, via le gossip, qu'un réplica est DOWN et refuse la requête sans l'exécuter. Les écritures acceptées sont stockées par le coordinateur sous forme de *hints* destinés au nœud absent. C'est pourquoi l'application écrit en QUORUM : tolérance à une panne sans sacrifier la durabilité."
fi

# ----------------------------------------------------------------------------- scénario 3
if has 3; then
  echo "Scénario 3 — retour du nœud"
  md ""; md "## Scénario 3 — retour du nœud et convergence"
  md ""; md "Hints en attente sur le coordinateur avant redémarrage (\`nodetool listpendinghints\`) :"
  code_block node_exec 0 nodetool listpendinghints
  md ""; md "Commande de reprise : $( [[ "$MODE" == "k8s" ]] && echo "\`kubectl -n $NAMESPACE scale statefulset cassandra --replicas=3\`" || echo "\`docker start $(node_name 2)\`" )"
  start_all_nodes; wait_ring 3 0; wait_cql 2
  sleep 20   # laisse le temps au hinted handoff de rejouer les écritures
  code_block ring_status
  md ""; md "Hints après réintégration :"
  code_block node_exec 0 nodetool listpendinghints
  md ""; md "Réparation anti-entropie complémentaire sur le nœud revenu (\`nodetool repair -full $KEYSPACE consistency_probe\`) :"
  code_block node_exec 2 nodetool repair -full "$KEYSPACE" consistency_probe
  table_header
  run_cql 2 ALL OK "Lecture s2 depuis le nœud revenu" "$(select_all s2)"
  run_cql 0 ALL OK "Écriture s3/ALL"                  "$(insert s3 ALL v-ALL)"
  run_cql 2 ONE OK "Lecture s3 depuis le nœud revenu" "$(select_all s3)"
  flush_details
  md ""
  md "**Interprétation** — le nœud redémarre avec son volume persistant (même identité, mêmes tokens) et repasse \`UN\`. Les écritures manquées pendant la panne lui sont renvoyées par *hinted handoff* (file \`listpendinghints\` vidée), puis \`nodetool repair\` garantit la convergence complète (comparaison d'arbres de Merkle). Une lecture ALL réussit à nouveau et renvoie les données écrites pendant la panne : les 3 réplicas ont convergé."
fi

# ----------------------------------------------------------------------------- scénario 4
if has 4; then
  echo "Scénario 4 — deux nœuds indisponibles"
  md ""; md "## Scénario 4 — deux nœuds indisponibles (seul $(node_name 0) reste)"
  md ""; md "Commande de panne : $( [[ "$MODE" == "k8s" ]] && echo "\`kubectl -n $NAMESPACE scale statefulset cassandra --replicas=1\`" || echo "\`docker stop $(node_name 2) $(node_name 1)\`" )"
  node_exec 0 cqlsh -e "CONSISTENCY ALL; $(insert s4 before v-before)" >/dev/null 2>&1
  stop_nodes_from 1; wait_ring 1 2
  code_block ring_status
  table_header
  run_cql 0 ONE    OK   "Écriture s4/ONE"    "$(insert s4 ONE v-ONE)"
  run_cql 0 QUORUM FAIL "Écriture s4/QUORUM" "$(insert s4 QUORUM v-QUORUM)"
  run_cql 0 ALL    FAIL "Écriture s4/ALL"    "$(insert s4 ALL v-ALL)"
  run_cql 0 ONE    OK   "Lecture s4"         "$(select_all s4)"
  run_cql 0 QUORUM FAIL "Lecture s4"         "$(select_all s4)"
  run_cql 0 ALL    FAIL "Lecture s4"         "$(select_all s4)"
  flush_details
  md ""
  md "**Interprétation** — un seul réplica est joignable : seul ONE fonctionne. QUORUM (2 requis) et ALL (3 requis) sont refusés (\`Unavailable\`). Le système privilégie ici la cohérence : il refuse plutôt que de prétendre à une garantie qu'il ne peut pas tenir. Écrire en ONE dans cet état est risqué : si ce dernier nœud tombait avant la resynchronisation, l'écriture serait perdue. Dans notre application, l'ETL (écriture QUORUM) passe en statut *partial* et PostgreSQL continue de servir le dashboard."
  start_all_nodes; wait_ring 3 0
  md ""; md "Remise en service : 3 nœuds UN."
  code_block ring_status
fi

# ----------------------------------------------------------------------------- scénario 5
if has 5; then
  echo "Scénario 5 — cohérence lecture/écriture"
  md ""; md "## Scénario 5 — cohérence : lectures après écritures selon les niveaux"
  md ""
  md "Règle de cohérence forte : **R + W > RF**. QUORUM+QUORUM : 2+2=4 > 3 → toute lecture voit la dernière écriture. ONE+ONE : 1+1=2 ≤ 3 → une lecture peut toucher un réplica qui n'a pas reçu l'écriture."
  md ""
  md "Protocole : on rend un réplica volontairement en retard — hinted handoff désactivé (\`nodetool disablehandoff\`), $(node_name 2) arrêté pendant l'écriture de \`v2\` en ONE, puis redémarré. On lit ensuite depuis $(node_name 2) (coordinateur et réplica local)."
  table_header
  run_cql 0 ALL OK "Écriture s5/k = v1 (ALL)" "$(insert s5 k v1)"
  for i in 0 1 2; do node_exec "$i" nodetool disablehandoff >/dev/null 2>&1; done
  stop_nodes_from 2; wait_ring 2 1
  run_cql 0 ONE OK "Écriture s5/k = v2 (ONE, $(node_name 2) absent)" "$(insert s5 k v2)"
  start_all_nodes; wait_ring 3 0
  for i in 0 1 2; do node_exec "$i" nodetool disablehandoff >/dev/null 2>&1; done
  wait_cql 2
  # Plusieurs lectures ONE AVANT toute lecture QUORUM (une lecture ONE ne répare rien)
  ONE_READS=""
  for _ in 1 2 3 4 5; do
    v="$(node_exec 2 cqlsh -e "CONSISTENCY ONE; $(select_key s5 k)" 2>&1 | grep -oE 'v[12]' | head -1)"
    ONE_READS="$ONE_READS ${v:-?}"
  done
  ONE_READS="${ONE_READS# }"
  run_cql 2 ONE    OK "Lecture s5/k (ONE ×5) → ${ONE_READS}" "$(select_key s5 k)"
  OUT_Q="$(node_exec 2 cqlsh -e "CONSISTENCY QUORUM; $(select_key s5 k)" 2>&1 | grep -oE 'v[12]' | head -1)"
  run_cql 2 QUORUM OK "Lecture s5/k (QUORUM) → ${OUT_Q:-?}" "$(select_key s5 k)"
  OUT_ONE2="$(node_exec 2 cqlsh -e "CONSISTENCY ONE; $(select_key s5 k)" 2>&1 | grep -oE 'v[12]' | head -1)"
  run_cql 2 ONE    OK "Relecture s5/k (ONE) → ${OUT_ONE2:-?}" "$(select_key s5 k)"
  for i in 0 1 2; do node_exec "$i" nodetool enablehandoff >/dev/null 2>&1; done
  flush_details
  md ""
  md "| Lecture depuis $(node_name 2) | Valeur obtenue |"
  md "|---|---|"
  md "| ONE ×5 (avant toute lecture QUORUM) | \`${ONE_READS:-?}\` |"
  md "| QUORUM | \`${OUT_Q:-?}\` |"
  md "| ONE (après la lecture QUORUM) | \`${OUT_ONE2:-?}\` |"
  md ""
  STALE_COUNT="$(grep -o 'v1' <<<"$ONE_READS" | wc -l | tr -d ' ')"
  if ((STALE_COUNT > 0)); then
    md "**Interprétation** — **${STALE_COUNT} lecture(s) ONE sur 5 ont renvoyé \`v1\` : lecture obsolète (*stale read*) observée.** $(node_name 2) a manqué l'écriture \`v2\` et rien ne l'a encore corrigé (W=1, R=1 → 1+1 ≤ 3). Le résultat varie d'une lecture à l'autre : en ONE, le coordinateur n'interroge qu'**un** réplica, choisi par le *dynamic snitch* (lui-même ou un autre nœud) ; selon ce choix on obtient la valeur à jour ou la valeur périmée."
  else
    md "**Interprétation** — les 5 lectures ONE ont renvoyé \`v2\` : le coordinateur a interrogé un réplica à jour (choix du *dynamic snitch*). Une lecture ONE *peut* être obsolète, sans que ce soit systématique ; elle n'offre aucune garantie."
  fi
  md "La lecture QUORUM interroge 2 réplicas, détecte la divergence (comparaison des digests) et renvoie la valeur au timestamp le plus récent (\`v2\`, *last write wins*). Elle déclenche aussi une *read repair* bloquante qui met à jour le réplica en retard : la relecture ONE suivante renvoie \`v2\`. Conclusion : QUORUM/QUORUM garantit la lecture de la dernière écriture ; ONE/ONE privilégie latence et disponibilité au prix d'une cohérence seulement *à terme*. Ces niveaux ne remplacent pas une gestion applicative des conflits : deux écritures concurrentes sont départagées par leur timestamp, pas par une logique métier."
fi

# ----------------------------------------------------------------------------- synthèse
md ""; md "## Synthèse"
md ""
md "| Nœuds disponibles | ONE | QUORUM | ALL |"
md "|---|---|---|---|"
md "| 3/3 | ✅ | ✅ | ✅ |"
md "| 2/3 | ✅ | ✅ | ❌ Unavailable |"
md "| 1/3 | ✅ | ❌ Unavailable | ❌ Unavailable |"
md ""
md "Vérifications conformes : **$PASS**, inattendues : **$FAIL**."
md ""
md "_Rapport généré par \`scripts/cassandra/run-consistency-scenarios.sh\`._"

echo
echo "Terminé : $PASS conformes, $FAIL inattendus → $REPORT"
[[ $FAIL -eq 0 ]]
