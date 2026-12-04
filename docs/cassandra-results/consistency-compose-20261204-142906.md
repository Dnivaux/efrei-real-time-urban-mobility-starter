# Résultats des tests de cohérence Cassandra — 2026-12-04 14:29:10

- Environnement : **compose**
- Keyspace : `mobility` — table de test `mobility.consistency_probe`
- Simulation de panne : `docker stop` / `docker start`
- Commandes : `cqlsh -e "CONSISTENCY <CL>; <requête>"` exécuté dans le pod/conteneur coordinateur
- Règle : une requête réussit si **au moins N réplicas** répondent — ONE=1, QUORUM=⌊RF/2⌋+1=2, ALL=RF=3.

## Topologie initiale

Commande : `nodetool status mobility` (colonne *Owns (effective)* = 100 % sur chaque nœud : chaque nœud détient une réplique de toutes les données, RF=3 sur 3 nœuds).

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  172.21.0.4  86.85 KiB   16      100.0%            7b6ef77c-9fc4-4c63-9b7f-4ff243287c59  rack1
UN  172.21.0.3  86.85 KiB   16      100.0%            908fd538-84ed-4115-94d0-fc4992dc8819  rack1
UN  172.21.0.2  111.44 KiB  16      100.0%            c6622f10-46f8-4d9a-9563-ccb8ab95ee2d  rack1

```

Définition du keyspace (`DESCRIBE KEYSPACE mobility`) :

```text
CREATE KEYSPACE mobility WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': '3'}  AND durable_writes = true;
```

## Scénario 1 — cluster sain (3/3 nœuds UN)

| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |
|---|---|---|---|---|---|---|
| Écriture s1/ONE | `ONE` | mobility-cassandra-0 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s1/QUORUM | `QUORUM` | mobility-cassandra-0 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s1/ALL | `ALL` | mobility-cassandra-0 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s1 (toutes clés) | `ONE` | mobility-cassandra-1 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s1 (toutes clés) | `QUORUM` | mobility-cassandra-1 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s1 (toutes clés) | `ALL` | mobility-cassandra-1 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |

<details><summary>Sorties cqlsh</summary>

- **Lecture s1 (toutes clés)** (`ONE`) → ` key \| value --------+---------- (3 rows) `
- **Lecture s1 (toutes clés)** (`QUORUM`) → ` key \| value --------+---------- (3 rows) `
- **Lecture s1 (toutes clés)** (`ALL`) → ` key \| value --------+---------- (3 rows) `

</details>

Placement des répliques de la partition `s1` (`nodetool getendpoints mobility consistency_probe s1`) :

```text
172.21.0.3
172.21.0.2
172.21.0.4
```

**Interprétation** — les trois nœuds sont disponibles : chaque niveau obtient le nombre de réponses requis (1, 2 ou 3). Les lectures, exécutées depuis un autre coordinateur (`mobility-cassandra-1`), renvoient les trois valeurs : la donnée est bien répliquée sur les 3 nœuds (`getendpoints` liste 3 adresses). La différence entre niveaux porte ici uniquement sur la latence (ALL attend le réplica le plus lent).

## Scénario 2 — un nœud indisponible (mobility-cassandra-2 arrêté)

Commande de panne : `docker stop mobility-cassandra-2`

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
DN  172.21.0.4  91.99 KiB   16      100.0%            7b6ef77c-9fc4-4c63-9b7f-4ff243287c59  rack1
UN  172.21.0.3  86.85 KiB   16      100.0%            908fd538-84ed-4115-94d0-fc4992dc8819  rack1
UN  172.21.0.2  116.58 KiB  16      100.0%            c6622f10-46f8-4d9a-9563-ccb8ab95ee2d  rack1

```

| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |
|---|---|---|---|---|---|---|
| Écriture s2/ONE | `ONE` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s2/QUORUM | `QUORUM` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s2/ALL | `ALL` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |
| Lecture s2 | `ONE` | mobility-cassandra-1 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s2 | `QUORUM` | mobility-cassandra-1 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s2 | `ALL` | mobility-cassandra-1 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |

<details><summary>Sorties cqlsh</summary>

- **Écriture s2/ALL** (`ALL`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\'`
- **Lecture s2** (`ONE`) → ` key \| value --------+---------- (2 rows) `
- **Lecture s2** (`QUORUM`) → ` key \| value --------+---------- (2 rows) `
- **Lecture s2** (`ALL`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\'`

</details>

**Interprétation** — 2 réplicas sur 3 répondent. ONE (1 requis) et QUORUM (2 requis) réussissent : le cluster reste disponible en lecture/écriture malgré la perte d'un nœud. ALL (3 requis) échoue immédiatement avec `Unavailable` : le coordinateur sait, via le gossip, qu'un réplica est DOWN et refuse la requête sans l'exécuter. Les écritures acceptées sont stockées par le coordinateur sous forme de *hints* destinés au nœud absent. C'est pourquoi l'application écrit en QUORUM : tolérance à une panne sans sacrifier la durabilité.

## Scénario 3 — retour du nœud et convergence

Hints en attente sur le coordinateur avant redémarrage (`nodetool listpendinghints`) :

```text
This node does not have any pending hints
```

Commande de reprise : `docker start mobility-cassandra-2`

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  172.21.0.4  150.73 KiB  16      100.0%            7b6ef77c-9fc4-4c63-9b7f-4ff243287c59  rack1
UN  172.21.0.3  91.99 KiB   16      100.0%            908fd538-84ed-4115-94d0-fc4992dc8819  rack1
UN  172.21.0.2  116.58 KiB  16      100.0%            c6622f10-46f8-4d9a-9563-ccb8ab95ee2d  rack1

```

Hints après réintégration :

```text
This node does not have any pending hints
```

Réparation anti-entropie complémentaire sur le nœud revenu (`nodetool repair -full mobility consistency_probe`) :

```text
[2026-12-04 13:30:47,128] Starting repair command #1 (e9e8f130-efe6-11f1-a9b1-6d01d4099962), repairing keyspace mobility with repair options (parallelism: parallel, primary range: false, incremental: false, job threads: 1, ColumnFamilies: [consistency_probe], dataCenters: [], hosts: [], previewKind: NONE, # of ranges: 48, pull repair: false, force repair: false, optimise streams: false, ignore unreplicated keyspaces: false, repairPaxos: true, paxosOnly: false)
[2026-12-04 13:30:47,960] Repair session ea0af820-efe6-11f1-a9b1-6d01d4099962 for range [(-7990912568157700832,-7510459055892520543], (-7510459055892520543,-7079133131105503444], (3577563194810683654,3939291294690974221], (8397568674259070494,8635827204571904383], (6953505182896640909,7335216274588718954], (1067480152724308119,1357505878868187354], (1783792380149316744,2214803861079984827], (3133994206723994627,3577563194810683654], (-2959856342344993915,-2544218682773354035], (-1332538336101372890,-935215483752660099], (4191370723652952844,4668860305502895913], (2481521294575745365,2881734610000925663], (8025005799236673722,8397568674259070494], (-935215483752660099,-543394527142314666], (-8911048860060586129,-8586214937118100083], (-275258458763955838,89589296330819456], (6313065623655187953,6673084768286477718], (6673084768286477718,6953505182896640909], (8635827204571904383,9042857203979100737], (3939291294690974221,4191370723652952844], (323205232192782988,702886993752158237], (89589296330819456,323205232192782988], (-4944893315465700423,-4451650550053433271], (-6364837666707842451,-6113848238644714803], (702886993752158237,1067480152724308119], (-6774543363181626902,-6364837666707842451], (2881734610000925663,3133994206723994627], (-7079133131105503444,-6774543363181626902], (5181729609371106374,5513236952994057671], (2214803861079984827,2481521294575745365], (6008576066109219644,6313065623655187953], (-2544218682773354035,-2175875491146578717], (1357505878868187354,1783792380149316744], (-5247599215836144857,-4944893315465700423], (4668860305502895913,5181729609371106374], (-5695170555734025245,-5247599215836144857], (-4451650550053433271,-3895769515136509335], (7335216274588718954,7571486214798840986], (7571486214798840986,8025005799236673722], (-6113848238644714803,-5695170555734025245], (-543394527142314666,-275258458763955838], (-3895769515136509335,-3484286306974897773], (5513236952994057671,6008576066109219644], (-2175875491146578717,-1894281754460999135], (-1894281754460999135,-1332538336101372890], (9042857203979100737,-8911048860060586129], (-8586214937118100083,-7990912568157700832], (-3484286306974897773,-2959856342344993915]] finished (progress: 57%)
[2026-12-04 13:30:47,991] Repair completed successfully
[2026-12-04 13:30:47,991] Repair command #1 finished in 0 seconds
[2026-12-04 13:30:48,017] condition satisfied queried for parent session status and discovered repair completed.
[2026-12-04 13:30:48,017] Repair completed successfully
```

| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |
|---|---|---|---|---|---|---|
| Lecture s2 depuis le nœud revenu | `ALL` | mobility-cassandra-2 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s3/ALL | `ALL` | mobility-cassandra-0 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s3 depuis le nœud revenu | `ONE` | mobility-cassandra-2 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |

<details><summary>Sorties cqlsh</summary>

- **Lecture s2 depuis le nœud revenu** (`ALL`) → ` key \| value --------+---------- (2 rows) `
- **Lecture s3 depuis le nœud revenu** (`ONE`) → ` key \| value -----+------- (1 rows) `

</details>

**Interprétation** — le nœud redémarre avec son volume persistant (même identité, mêmes tokens) et repasse `UN`. Les écritures manquées pendant la panne lui sont renvoyées par *hinted handoff* (file `listpendinghints` vidée), puis `nodetool repair` garantit la convergence complète (comparaison d'arbres de Merkle). Une lecture ALL réussit à nouveau et renvoie les données écrites pendant la panne : les 3 réplicas ont convergé.

## Scénario 4 — deux nœuds indisponibles (seul mobility-cassandra-0 reste)

Commande de panne : `docker stop mobility-cassandra-2 mobility-cassandra-1`

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
DN  172.21.0.4  150.73 KiB  16      100.0%            7b6ef77c-9fc4-4c63-9b7f-4ff243287c59  rack1
DN  172.21.0.3  97.14 KiB   16      100.0%            908fd538-84ed-4115-94d0-fc4992dc8819  rack1
UN  172.21.0.2  121.73 KiB  16      100.0%            c6622f10-46f8-4d9a-9563-ccb8ab95ee2d  rack1

```

| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |
|---|---|---|---|---|---|---|
| Écriture s4/ONE | `ONE` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s4/QUORUM | `QUORUM` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |
| Écriture s4/ALL | `ALL` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |
| Lecture s4 | `ONE` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s4 | `QUORUM` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |
| Lecture s4 | `ALL` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=DN, 172.21.0.2=UN | FAIL | **FAIL** | ✅ conforme |

<details><summary>Sorties cqlsh</summary>

- **Écriture s4/QUORUM** (`QUORUM`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level QUORUM" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_repl`
- **Écriture s4/ALL** (`ALL`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\'`
- **Lecture s4** (`ONE`) → ` key \| value --------+---------- before \| v-before (2 rows) `
- **Lecture s4** (`QUORUM`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level QUORUM" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_repl`
- **Lecture s4** (`ALL`) → `<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 127.0.0.1:9042 dc1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level ALL" info={\'consistency\': \'ALL\', \'required_replicas\': 3, \'alive_replicas\'`

</details>

**Interprétation** — un seul réplica est joignable : seul ONE fonctionne. QUORUM (2 requis) et ALL (3 requis) sont refusés (`Unavailable`). Le système privilégie ici la cohérence : il refuse plutôt que de prétendre à une garantie qu'il ne peut pas tenir. Écrire en ONE dans cet état est risqué : si ce dernier nœud tombait avant la resynchronisation, l'écriture serait perdue. Dans notre application, l'ETL (écriture QUORUM) passe en statut *partial* et PostgreSQL continue de servir le dashboard.

Remise en service : 3 nœuds UN.

```text
Datacenter: dc1
===============
Status=Up/Down
|/ State=Normal/Leaving/Joining/Moving
--  Address     Load        Tokens  Owns (effective)  Host ID                               Rack 
UN  172.21.0.4  268.08 KiB  16      100.0%            7b6ef77c-9fc4-4c63-9b7f-4ff243287c59  rack1
UN  172.21.0.3  169.14 KiB  16      100.0%            908fd538-84ed-4115-94d0-fc4992dc8819  rack1
UN  172.21.0.2  121.73 KiB  16      100.0%            c6622f10-46f8-4d9a-9563-ccb8ab95ee2d  rack1

```

## Scénario 5 — cohérence : lectures après écritures selon les niveaux

Règle de cohérence forte : **R + W > RF**. QUORUM+QUORUM : 2+2=4 > 3 → toute lecture voit la dernière écriture. ONE+ONE : 1+1=2 ≤ 3 → une lecture peut toucher un réplica qui n'a pas reçu l'écriture.

Protocole : on rend un réplica volontairement en retard — hinted handoff désactivé (`nodetool disablehandoff`), mobility-cassandra-2 arrêté pendant l'écriture de `v2` en ONE, puis redémarré. On lit ensuite depuis mobility-cassandra-2 (coordinateur et réplica local).

| Opération | CL | Coordinateur | État des nœuds | Attendu | Obtenu | Verdict |
|---|---|---|---|---|---|---|
| Écriture s5/k = v1 (ALL) | `ALL` | mobility-cassandra-0 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Écriture s5/k = v2 (ONE, mobility-cassandra-2 absent) | `ONE` | mobility-cassandra-0 | 172.21.0.4=DN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s5/k (ONE ×5) → v2 v2 v1 v1 v1 | `ONE` | mobility-cassandra-2 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Lecture s5/k (QUORUM) → v2 | `QUORUM` | mobility-cassandra-2 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |
| Relecture s5/k (ONE) → v2 | `ONE` | mobility-cassandra-2 | 172.21.0.4=UN, 172.21.0.3=UN, 172.21.0.2=UN | OK | **OK** | ✅ conforme |

<details><summary>Sorties cqlsh</summary>

- **Lecture s5/k (ONE ×5) → v2 v2 v1 v1 v1** (`ONE`) → ` key \| value -----+------- k \| v1 (1 rows) `
- **Lecture s5/k (QUORUM) → v2** (`QUORUM`) → ` key \| value -----+------- k \| v2 (1 rows) `
- **Relecture s5/k (ONE) → v2** (`ONE`) → ` key \| value -----+------- k \| v2 (1 rows) `

</details>

| Lecture depuis mobility-cassandra-2 | Valeur obtenue |
|---|---|
| ONE ×5 (avant toute lecture QUORUM) | `v2 v2 v1 v1 v1` |
| QUORUM | `v2` |
| ONE (après la lecture QUORUM) | `v2` |

**Interprétation** — **3 lecture(s) ONE sur 5 ont renvoyé `v1` : lecture obsolète (*stale read*) observée.** mobility-cassandra-2 a manqué l'écriture `v2` et rien ne l'a encore corrigé (W=1, R=1 → 1+1 ≤ 3). Le résultat varie d'une lecture à l'autre : en ONE, le coordinateur n'interroge qu'**un** réplica, choisi par le *dynamic snitch* (lui-même ou un autre nœud) ; selon ce choix on obtient la valeur à jour ou la valeur périmée.
La lecture QUORUM interroge 2 réplicas, détecte la divergence (comparaison des digests) et renvoie la valeur au timestamp le plus récent (`v2`, *last write wins*). Elle déclenche aussi une *read repair* bloquante qui met à jour le réplica en retard : la relecture ONE suivante renvoie `v2`. Conclusion : QUORUM/QUORUM garantit la lecture de la dernière écriture ; ONE/ONE privilégie latence et disponibilité au prix d'une cohérence seulement *à terme*. Ces niveaux ne remplacent pas une gestion applicative des conflits : deux écritures concurrentes sont départagées par leur timestamp, pas par une logique métier.

## Synthèse

| Nœuds disponibles | ONE | QUORUM | ALL |
|---|---|---|---|
| 3/3 | ✅ | ✅ | ✅ |
| 2/3 | ✅ | ✅ | ❌ Unavailable |
| 1/3 | ✅ | ❌ Unavailable | ❌ Unavailable |

Vérifications conformes : **26**, inattendues : **0**.

_Rapport généré par `scripts/cassandra/run-consistency-scenarios.sh`._
