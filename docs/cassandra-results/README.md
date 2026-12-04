# Rapports des tests de cohérence Cassandra

Chaque fichier est produit **automatiquement** par
[`scripts/cassandra/run-consistency-scenarios.sh`](../../scripts/cassandra/run-consistency-scenarios.sh)
lors d'une exécution réelle (nom : `consistency-<mode>-<date>.md`).

| Fichier | Environnement |
|---|---|
| [`consistency-compose-20261204-142906.md`](consistency-compose-20261204-142906.md) | Cluster 3 nœuds Cassandra 5.0 (`docker-compose.cassandra-cluster.yml`) — **26/26 conformes, lecture obsolète observée** |
| `consistency-k8s-<date>.md` | **À produire sur le serveur K3s de production** (`make cassandra-tests`) et à versionner |

Le protocole et l'analyse sont décrits dans [docs/cassandra.md](../cassandra.md).
