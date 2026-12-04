# Cassandra — réplication et cohérence

## Rôle dans l'architecture

Cassandra stocke l'**historique** des snapshots : une ligne par véhicule et par ingestion
(~5 000 lignes toutes les 5 min, ~1,4 M lignes/jour) et les agrégats de flotte. C'est une charge
d'écriture continue, append-only, interrogée par clé (un véhicule, un jour), avec une rétention
limitée : le cas d'usage type de Cassandra. PostgreSQL garde l'état courant, filtrable et agrégeable.

## Déploiement Kubernetes ([`k8s/base/cassandra/`](../k8s/base/cassandra))

| Élément | Configuration |
|---|---|
| StatefulSet `cassandra` | **3 réplicas**, `podManagementPolicy: OrderedReady` (bootstrap nœud par nœud), identités stables `cassandra-0..2` |
| Stockage | `volumeClaimTemplates` : **un PVC de 5 Gi par pod** (`data-cassandra-N`), conservé si le pod est recréé |
| Service headless `cassandra` | `clusterIP: None` + `publishNotReadyAddresses` : DNS stable par pod (`cassandra-0.cassandra.mobility.svc.cluster.local`) pour le gossip et les clients |
| Seeds | `cassandra-0` |
| Topologie | `GossipingPropertyFileSnitch`, datacenter `dc1`, rack `rack1`, 16 vnodes par nœud |
| Probes | startup, readiness et liveness sur le port CQL 9042 (ouvert seulement quand le nœud a rejoint l'anneau). Pas de `nodetool` dans les probes : chaque appel lance une JVM dans le conteneur — lors des tests, cela a provoqué un OOMKill |
| Arrêt propre | `preStop: nodetool drain`, `terminationGracePeriodSeconds: 120` |
| Disponibilité | PodDisruptionBudget `maxUnavailable: 1` : une maintenance ne peut jamais casser le QUORUM |
| Répartition | anti-affinité *preferred* par hôte : nœuds séparés sur un cluster multi-machines, déployable sur un serveur unique |
| Ressources | heap 1 Go, requête 2 Gi / limite 2,5 Gi par nœud — marge pour le hors-heap et `nodetool` (overlay local : heap 512 Mo, limite 1,5 Gi) |
| Accès réseau | NetworkPolicy : pairs Cassandra, API, ETL, Jobs de schéma / tests uniquement |

> Sur un serveur K3s mono-nœud, les 3 nœuds Cassandra sont 3 processus distincts, avec 3 volumes
> distincts et 3 adresses distinctes : la réplication sur trois réplicas est réelle, mais une panne de
> la machine elle-même les emporte tous. En production on répartirait les pods sur 3 machines (la règle
> d'anti-affinité le fait automatiquement dès que plusieurs nœuds K8s existent).

## Keyspace ([`database/cassandra/schema.cql`](../database/cassandra/schema.cql))

```sql
CREATE KEYSPACE IF NOT EXISTS mobility
  WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 3}
  AND durable_writes = true;
```

- **NetworkTopologyStrategy** : stratégie recommandée en production, RF défini par datacenter (prête
  pour un second DC), place les répliques sur des racks différents quand il y en a plusieurs.
- **RF = 3** sur `dc1` : chaque partition existe en 3 exemplaires, un par nœud.
- Créé par le Job `cassandra-schema` (après la disponibilité des 3 nœuds) ; l'ETL et l'API vérifient
  aussi le schéma au démarrage (`IF NOT EXISTS`, RF lu dans `CASSANDRA_REPLICATION_FACTOR`).
- Le fichier est **généré depuis le code** (`make schemas`) et un test vérifie qu'il ne diverge pas.

Vérification de la topologie et de la répartition :

```bash
kubectl -n mobility exec cassandra-0 -- nodetool status mobility            # 3 × UN, Owns 100 %
kubectl -n mobility exec cassandra-0 -- nodetool describering mobility | head
kubectl -n mobility exec cassandra-0 -- nodetool getendpoints mobility vehicle_history <vehicle_id>  # 3 IP
kubectl -n mobility exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE mobility"
```

## Facteur de réplication (RF) vs niveau de cohérence (CL)

| | Facteur de réplication (RF) | Niveau de cohérence (CL) |
|---|---|---|
| Nature | Propriété **du keyspace** (stockage) | Propriété **de chaque requête** (client) |
| Question | Combien de copies de chaque donnée existent ? | Combien de répliques doivent répondre pour que la requête réussisse ? |
| Défini | `CREATE/ALTER KEYSPACE ... replication` | `CONSISTENCY QUORUM` (cqlsh) ou `statement.consistency_level` (driver) |
| Effet | Durabilité, tolérance aux pannes maximale | Compromis latence / disponibilité / fraîcheur des lectures |
| Ici | RF = 3 | Écriture QUORUM, lecture ONE (configurables) |

Avec RF = 3 :

| CL | Réponses requises | Pannes tolérées | Usage |
|---|---|---|---|
| ONE | 1 | 2 | Latence minimale, cohérence à terme |
| QUORUM | ⌊3/2⌋ + 1 = 2 | 1 | Équilibre ; **R + W > RF** si lecture et écriture en QUORUM → lecture de la dernière écriture garantie |
| ALL | 3 | 0 | Cohérence maximale, aucune tolérance aux pannes |

**Choix de l'application** : l'ETL écrit en **QUORUM** (une écriture acquittée existe sur au moins 2
nœuds : elle survit à la perte d'un nœud) et l'API lit en **ONE** (le dashboard privilégie la latence ;
une courbe d'historique en retard de quelques secondes est acceptable). W + R = 3 = RF : cohérence à
terme, assumée. Pour une lecture forte, `CASSANDRA_READ_CONSISTENCY=QUORUM` suffit (2 + 2 > 3).

Écriture : le coordinateur envoie **toujours** la mutation aux 3 répliques ; le CL fixe seulement le
nombre d'accusés attendus. Une réplique absente reçoit plus tard la donnée par *hinted handoff*,
*read repair* ou `nodetool repair`.

## Protocole de test des 5 scénarios

Script : [`scripts/cassandra/run-consistency-scenarios.sh`](../scripts/cassandra/run-consistency-scenarios.sh)

```bash
scripts/cassandra/run-consistency-scenarios.sh              # sur le cluster Kubernetes (défaut)
MODE=compose scripts/cassandra/run-consistency-scenarios.sh # cluster 3 nœuds docker compose
SCENARIOS="2 3" scripts/cassandra/run-consistency-scenarios.sh   # sous-ensemble
```

- Table dédiée `mobility.consistency_probe`, vidée au début (ne touche pas les données métier).
- Requêtes exécutées avec `cqlsh -e "CONSISTENCY <CL>; <requête>"` dans le pod coordinateur.
- **Panne réelle** : réduction du StatefulSet (`kubectl scale statefulset cassandra --replicas=2` puis
  `=1`) — le pod est arrêté (avec `nodetool drain`), son PVC est conservé ; retour par `--replicas=3`.
- Pour chaque opération, le rapport consigne : commande, CL, coordinateur, **état des nœuds** (lu par
  `nodetool status` au moment de la requête), résultat attendu, **résultat obtenu**, verdict, sortie cqlsh,
  puis une interprétation par scénario.
- Rapport Markdown horodaté dans [`docs/cassandra-results/`](cassandra-results/).

| # | Scénario | Opérations | Attendu |
|---|---|---|---|
| 1 | Cluster sain (3/3) | écritures + lectures ONE / QUORUM / ALL, `getendpoints` | tout réussit, 3 répliques |
| 2 | 1 nœud arrêté (2/3) | idem | ONE ✅ QUORUM ✅ ALL ❌ (`Unavailable`) |
| 3 | Retour du nœud | `listpendinghints`, redémarrage, `repair`, lecture ALL depuis le nœud revenu | réintégration `UN`, données écrites pendant la panne présentes |
| 4 | 2 nœuds arrêtés (1/3) | idem | ONE ✅ QUORUM ❌ ALL ❌ |
| 5 | Cohérence | v1 en ALL ; hinted handoff coupé ; v2 en ONE pendant l'absence d'un nœud ; lectures ONE / QUORUM / ONE depuis ce nœud | ONE peut lire **v1 (obsolète)** ; QUORUM lit **v2** et répare ; la relecture ONE lit v2 |


## Résultats (exécution réelle du 4 décembre 2026, 14 h 29)

Rapport complet, généré par le script : [`cassandra-results/consistency-compose-20261204-142906.md`](cassandra-results/consistency-compose-20261204-142906.md)
— cluster **3 nœuds Cassandra 5.0** (`docker-compose.cassandra-cluster.yml`), keyspace `mobility` en
`NetworkTopologyStrategy {'dc1': 3}`, pannes réelles par `docker stop` / `docker start`.

**Bilan : 26 vérifications conformes à la théorie, 0 inattendue.**

| Nœuds UP | Écriture ONE | Écriture QUORUM | Écriture ALL | Lecture ONE | Lecture QUORUM | Lecture ALL |
|---|---|---|---|---|---|---|
| 3/3 (scénario 1) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 2/3 (scénario 2) | ✅ | ✅ | ❌ `Unavailable` | ✅ | ✅ | ❌ `Unavailable` |
| 1/3 (scénario 4) | ✅ | ❌ `Unavailable` | ❌ `Unavailable` | ✅ | ❌ `Unavailable` | ❌ `Unavailable` |

- **Scénario 3 — retour du nœud** : `mobility-cassandra-2` redevient `UN` ; une lecture **ALL** coordonnée par
  ce nœud renvoie les 2 lignes écrites pendant son absence (hints rejoués puis `nodetool repair -full`
  terminé sans erreur) ; une écriture ALL est de nouveau acceptée.
- **Scénario 5 — cohérence** : `v1` écrit en ALL, puis `v2` écrit en ONE pendant l'arrêt de
  `mobility-cassandra-2` (hinted handoff désactivé pour garder ce réplica en retard). Depuis ce nœud :

  | Lecture | Valeurs obtenues |
  |---|---|
  | 5 × ONE (avant toute lecture QUORUM) | `v2 v2 v1 v1 v1` → **3 lectures obsolètes sur 5** |
  | QUORUM | `v2` |
  | ONE (après la lecture QUORUM) | `v2` |

  La **lecture obsolète est donc observée** : en ONE, un seul réplica répond et le *dynamic snitch* choisit
  tantôt le réplica à jour, tantôt le réplica en retard. L'écriture ONE a été envoyée aux 2 réplicas
  vivants, qui détiennent donc `v2` : QUORUM interroge 2 réplicas sur 3, en atteint forcément au moins un
  à jour, renvoie `v2` (*last write wins*) et déclenche une *read repair* : la lecture ONE suivante est
  cohérente. Sans cette circonstance, seule la règle R + W > RF (QUORUM + QUORUM) le garantit.

**Conséquence pour l'application** : l'ETL écrit en **QUORUM** et l'API lit en **ONE** (`mobility-config`).
Avec 1 nœud en panne, l'historique reste lisible et alimenté ; une lecture peut ponctuellement être en retard
d'un snapshot (5 min), ce qui est acceptable pour des courbes de tendance. Avec 2 nœuds en panne, les
écritures QUORUM échouent : l'ETL passe en statut `partial` et l'API sert l'historique depuis PostgreSQL
(`source: "postgres"`).

> Incident rencontré pendant la mise au point : le healthcheck initial du cluster compose (« un nœud `UN`
> existe ») laissait démarrer `cassandra-2` pendant le bootstrap de `cassandra-1` ; l'allocation de tokens
> étant déterministe, les deux nœuds ont obtenu **les mêmes tokens** et l'anneau ne comptait que 2 nœuds.
> Le healthcheck vérifie désormais que **le nœud lui-même** est en mode `NORMAL` et répond en CQL. Sur
> Kubernetes, `podManagementPolicy: OrderedReady` + sonde de démarrage CQL évitent ce problème.
