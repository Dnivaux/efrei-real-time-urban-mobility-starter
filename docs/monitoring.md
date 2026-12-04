# Monitoring technique (Prometheus / Grafana)

## Dashboard métier ≠ supervision technique

| | Dashboard métier (React) | Supervision technique (Grafana) |
|---|---|---|
| Public | Opérateurs de flotte, équipes terrain | Équipe Data / DevOps |
| Question | « Où sont les véhicules à recharger ? Quelle est la disponibilité ? » | « La plateforme fonctionne-t-elle ? Est-elle en train de se dégrader ? » |
| Données | Contenu des snapshots (positions, batteries, statuts, météo) | Métriques de fonctionnement (disponibilité, latence, erreurs, ressources, fraîcheur) |
| Source | API → PostgreSQL / Cassandra | Prometheus (scraping) |
| Granularité | Véhicule, filtre, période | Service, pod, nœud, requête |
| Exemple | 498 véhicules sous 20 % | Latence p95 de `/api/kpis`, nœud Cassandra down, pod en CrashLoop |

Les deux se rejoignent sur quelques indicateurs (âge du dernier snapshot, volumes ingérés) : côté métier
pour juger la fraîcheur affichée, côté technique pour alerter.

## Accès

| Environnement | Prometheus | Grafana |
|---|---|---|
| docker compose | http://localhost:9090 | http://localhost:3000 (identifiants : `.env`) |
| Kubernetes | `http://<serveur>:30090` | `http://<serveur>:30300` (Secret `grafana-admin`) |

Dashboard provisionné automatiquement : **Urban Mobility — Supervision technique** (dossier *Urban
Mobility*). Datasource et dashboard sont versionnés ([`monitoring/grafana/`](../monitoring/grafana)) ; le
JSON est généré par `monitoring/grafana/generate_dashboard.py`.

## Collecte

| Cible | Métriques | Découverte |
|---|---|---|
| API FastAPI `/metrics` | `http_requests_total{method,handler,status}`, `http_request_duration_seconds`, `mobility_dependency_up{name}`, `mobility_cassandra_node_up{address}`, `mobility_last_ingestion_timestamp_seconds` | Annotations de pod `prometheus.io/*` |
| ETL `:9100/metrics` | `etl_runs_total`, `etl_run_duration_seconds`, `etl_source_up`, `etl_vehicles_*`, `etl_fleet_*`, `etl_storage_write_errors_total` | Annotations de pod |
| postgres-exporter | `pg_up`, connexions, taille des bases, statistiques | Annotations de pod |
| node-exporter | CPU, mémoire, disque, réseau du serveur | DaemonSet annoté |
| cAdvisor (kubelet) | `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes` par pod | Rôle `node`, via l'API server |
| kubelet | `kubelet_volume_stats_*` (remplissage des PVC) | Rôle `node` |
| kube-state-metrics | `kube_pod_status_ready`, `kube_pod_container_status_restarts_total`, `kube_statefulset_*`… | Service |

L'état de Cassandra est observé **du point de vue des clients** : le driver de l'API publie l'état
up/down de chaque nœud (`mobility_cassandra_node_up`), complété par l'état des pods Cassandra
(kube-state-metrics). Les mêmes noms de jobs (`mobility-api`, `mobility-etl`, `postgres`) sont utilisés
en compose et en Kubernetes : alertes et dashboard sont identiques dans les deux environnements.

## Dashboard Grafana

| Ligne | Panneaux | Permet d'identifier |
|---|---|---|
| Disponibilité des services | API, ETL, PostgreSQL, nœuds Cassandra up, âge du dernier snapshot, pods non prêts | **un service ou un pod indisponible** |
| API FastAPI | requêtes/s par route, latence p95, taux de 5xx | une dégradation des performances |
| Pipeline ETL | exécutions par statut, durée p95, sources externes, volumes, rejets par motif | une source en panne, une baisse de qualité |
| Cassandra | état des nœuds (driver), pods Cassandra prêts | **une instance Cassandra injoignable** |
| Kubernetes — ressources | CPU et mémoire par pod, redémarrages, CPU/mémoire du nœud, remplissage des PVC | **une dégradation des ressources** |

## Alertes ([`monitoring/prometheus/alerts.yml`](../monitoring/prometheus/alerts.yml))

| Alerte | Condition | Sévérité |
|---|---|---|
| `ApiDown` | API non scrapée depuis 2 min | critical |
| `EtlStalled` | aucun snapshot réussi depuis 15 min | warning |
| `DottSourceDown` | flux GBFS indisponible | warning |
| `PostgresUnreachable` | PostgreSQL injoignable depuis l'API | critical |
| `CassandraNodeDown` | un nœud vu down par le driver | warning |
| `CassandraQuorumLost` | moins de 2 nœuds sur 3 → QUORUM impossible | critical |
| `HighApiErrorRate` | plus de 5 % de réponses 5xx | warning |
| `PodNotReady` | pod non prêt depuis 5 min | warning |
| `PodRestarting` | plus de 3 redémarrages en 15 min | warning |
| `HighMemoryUsage` | plus de 90 % de la limite mémoire | warning |

Consultation : Prometheus → *Alerts*. (Le routage vers un canal de notification via Alertmanager est
une extension possible.)

## Lecture rapide en cas d'incident

1. **Disponibilité des services** : quel composant est rouge ?
2. API rouge → `kubectl -n mobility get pods` / logs ; latence ou 5xx élevés → panneau API.
3. Âge du snapshot qui augmente → ligne ETL : source Dott en panne ? erreurs d'écriture ?
4. Nœuds Cassandra < 3 → `kubectl -n mobility exec cassandra-0 -- nodetool status` (à 2/3 le service
   continue en QUORUM ; à 1/3 l'historisation passe en *partial*).
5. Mémoire proche de la limite / redémarrages → ajuster les `resources` ou investiguer une fuite.
