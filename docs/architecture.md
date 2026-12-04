# Architecture technique

## Vue d'ensemble

```mermaid
flowchart TB
  subgraph Ext["Sources publiques (sans clé)"]
    GBFS["Dott GBFS Paris<br/>gbfs.json → free_bike_status, vehicle_types"]
    OM["Open-Meteo<br/>météo courante Paris"]
  end

  subgraph NS["Namespace Kubernetes « mobility »"]
    ETL["ETL (Deployment, 1 réplique, Recreate)<br/>extract → transform (Pandas) → load<br/>:9100/metrics"]
    PG[("PostgreSQL 16<br/>StatefulSet + PVC")]
    subgraph CS["Cassandra 5 — StatefulSet 3 réplicas"]
      C0[(cassandra-0)]
      C1[(cassandra-1)]
      C2[(cassandra-2)]
    end
    API["API FastAPI (Deployment ×2)<br/>/api/* + /metrics"]
    FE["Dashboard React (Deployment ×2)<br/>nginx : statique + proxy /api"]
    ING{{"Ingress Traefik"}}
    PROM["Prometheus"]
    GRAF["Grafana"]
  end

  GBFS --> ETL
  OM --> ETL
  ETL -- "transaction : upsert état courant,<br/>agrégats, météo, journal" --> PG
  ETL -- "historique, écriture QUORUM" --> CS
  API -- "état courant, KPIs, filtres" --> PG
  API -- "historique, lecture ONE<br/>(repli PostgreSQL)" --> CS
  FE -- "/api" --> API
  ING --> FE
  PROM -. scrape .-> ETL & API
  GRAF --> PROM
```

## Composants

| Composant | Rôle | Technologie |
|---|---|---|
| `mobility_common` | Règles métier uniques (seuils 20 % / 40 %, disponibilité, statut), configuration typée, schémas de données | Python, Pydantic Settings, SQLAlchemy Core |
| `data_pipeline` | ETL périodique (5 min) : extraction HTTP avec retries, nettoyage et enrichissement Pandas, chargement transactionnel PostgreSQL, historisation Cassandra | requests, pandas, psycopg 3, cassandra-driver, prometheus_client |
| `backend` | API REST en lecture : filtres communs, pagination, GeoJSON, KPIs, distributions, historique, santé | FastAPI, SQLAlchemy Core |
| `frontend` | Dashboard cartographique temps réel | React 19, TypeScript, Vite, MapLibre GL, Recharts |
| PostgreSQL | Source de vérité de l'**état courant** (dernier snapshot), référentiels, agrégats par snapshot, météo, journal d'ingestion | PostgreSQL 16 |
| Cassandra | **Historique** des positions/batteries par véhicule et des agrégats de flotte, conçu pour l'écriture massive et la rétention (TTL) | Cassandra 5, RF=3 |
| Prometheus / Grafana | Supervision technique | Prometheus 3, Grafana 11 |

## Flux de données

1. **Extraction** — `DottClient` lit `gbfs.json`, découvre les flux, télécharge `free_bike_status` (bloquant) et `vehicle_types` (non bloquant). `WeatherClient` interroge Open-Meteo (non bloquant). Retries exponentiels (urllib3) et timeouts.
2. **Transformation** — `transform_vehicles` rejette et comptabilise les enregistrements invalides (identifiant manquant, coordonnées hors de l'emprise Île-de-France, horodatage dans le futur), dédoublonne (dernier rapport conservé), normalise la batterie en % (fraction 0-1 → ×100), convertit l'autonomie en km, calcule `battery_level`, `status`, `is_available`, `is_stale`. Un `QualityReport` résume le run.
3. **Chargement PostgreSQL** — une seule transaction : upsert des types, remplacement de l'état courant (`vehicles_current`), météo si nouvelle observation, ligne d'agrégats `fleet_stats_snapshots`, journal `ingestion_runs` (statut, compteurs, rapport qualité JSON).
4. **Historisation Cassandra** — écritures concurrentes `vehicle_history` et `fleet_stats_by_day` en **QUORUM** avec TTL (3 jours par défaut). Un échec Cassandra rend le run `partial` sans bloquer le dashboard.
5. **Lecture** — l'API sert l'état courant depuis PostgreSQL ; l'historique depuis Cassandra en **ONE** (repli automatique sur `fleet_stats_snapshots` si Cassandra est indisponible, champ `source` dans la réponse).

## Modèles de données

### PostgreSQL (`database/postgres/schema.sql`)

| Table | Clé | Contenu |
|---|---|---|
| `vehicles_current` | `vehicle_id` | Dernier état de chaque véhicule (position, batterie %, autonomie km, flags, niveau, statut) — index sur batterie, statut, type |
| `vehicle_types` | `vehicle_type_id` | Référentiel GBFS (forme, propulsion, autonomie max) |
| `fleet_stats_snapshots` | `run_id` | Agrégats de chaque snapshot (totaux, critiques, moyennes, météo) |
| `weather_observations` | `observed_at` | Observations météo |
| `ingestion_runs` | `run_id` | Journal d'exécution de l'ETL et rapport qualité |

### Cassandra (`database/cassandra/schema.cql`)

Modélisation **orientée requêtes** :

| Table | Clé primaire | Requête servie |
|---|---|---|
| `vehicle_history` | `((vehicle_id), ingested_at DESC)` | « Historique des 24 dernières heures d'un véhicule » : une seule partition, lecture séquentielle triée |
| `fleet_stats_by_day` | `((day), ingested_at DESC)` | « Évolution de la flotte sur une période » : une partition par jour, bornée |
| `consistency_probe` | `((scenario), key)` | Tests de cohérence ONE / QUORUM / ALL |

`TimeWindowCompactionStrategy` (fenêtres de 6 h) + TTL : les SSTables expirées sont supprimées en bloc, sans tombstones coûteux.

## Choix technologiques

| Choix | Justification |
|---|---|
| **FastAPI** | Validation Pydantic, OpenAPI généré, performances, tests simples (`TestClient`) |
| **SQLAlchemy Core** (pas d'ORM) | Requêtes d'agrégation explicites, filtres composables partagés par tous les endpoints |
| **Pandas** dans l'ETL | Nettoyage vectorisé de ~5 000 véhicules par snapshot, exigé par le sujet |
| **PostgreSQL + Cassandra** | Polyglot persistence : relationnel pour l'état courant filtrable ; Cassandra pour un historique volumineux, en écriture continue, répliqué et tolérant aux pannes |
| **React + MapLibre** | Rendu WebGL de milliers de points, styles vectoriels libres (OpenFreeMap, sans clé API) |
| **nginx** devant le front | Statique + reverse-proxy `/api` : même origine, aucun CORS en production |
| **Kustomize** | Manifests déclaratifs natifs `kubectl`, overlays local/prod sans moteur de templates |
| **K3s** | Kubernetes certifié léger pour un serveur personnel ; Traefik et stockage local inclus |
| **GitHub Actions** | Pipeline principal (accord de l'enseignant) : runners hébergés, SonarQube éphémère, aucun serveur CI à maintenir ; runner auto-hébergé pour atteindre le cluster K3s |
| **Jenkins (JCasC)** | Variante auto-hébergée fournie (`Jenkinsfile`, `infra/ci/`) : mêmes étapes, même Quality Gate, configuration versionnée |

## Tolérance aux pannes

| Panne | Comportement |
|---|---|
| Flux Dott indisponible | Run `failed` journalisé, alerte `DottSourceDown`, le dashboard garde le dernier snapshot (indicateur de fraîcheur) |
| Open-Meteo indisponible | Run `partial`, données véhicules chargées |
| PostgreSQL indisponible | Readiness API en échec (503) → pods retirés du Service ; ETL : attente au démarrage puis runs `failed` |
| Cassandra : 1 nœud perdu | Transparent (écriture QUORUM 2/3, lecture ONE) |
| Cassandra : cluster injoignable | Run `partial`, API en mode `degraded` avec historique servi par PostgreSQL, reconnexion automatique |
| Pod en échec | Probes liveness/readiness, redémarrage, PDB, rolling update sans interruption |
| Déploiement défaillant | `scripts/deploy.sh` annule automatiquement le rollout (`kubectl rollout undo`) |
