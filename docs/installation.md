# Installation et configuration

## Pré-requis

| Outil | Version | Usage |
|---|---|---|
| Docker + Docker Compose | Docker 24+, Compose v2 | Stack locale, builds d'images |
| Python | 3.12 | ETL, API, tests |
| Node.js | 22 | Dashboard, tests front |
| kubectl | 1.30+ | Déploiement Kubernetes |
| make | — | Raccourcis (optionnel) |

> ⚠️ Cloner le dépôt dans un chemin **sans caractère `:`** (sinon venv, npm et montages Docker échouent).

## 1. Lancer toute la plateforme en local (docker compose)

```bash
git clone https://github.com/<votre-compte>/efrei-real-time-urban-mobility-starter.git urban-mobility
cd urban-mobility
cp .env.example .env            # puis remplacer les mots de passe « change-me »
docker compose up -d --build
docker compose ps               # tous les services « healthy » après ~2-3 min
make smoke                      # ou : scripts/smoke-test.sh http://localhost:8080
```

| URL | Service |
|---|---|
| http://localhost:8080 | Dashboard |
| http://localhost:8000/api/docs | API (Swagger) |
| http://localhost:9100/metrics | Métriques ETL |
| http://localhost:9090 | Prometheus |
| http://localhost:3000 | Grafana |

Arrêt : `docker compose down` (les volumes sont conservés ; `docker compose down -v` les supprime).

## 2. Développement sans conteneur applicatif

```bash
docker compose up -d postgres cassandra        # bases uniquement
make install                                   # .venv + node_modules
set -a; source .env; set +a                    # POSTGRES_HOST=localhost, etc.
.venv/bin/python -m etl --once                 # un snapshot
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev                     # http://localhost:5173 (proxy /api → :8000)
```

## 3. Cluster Cassandra 3 nœuds en local

```bash
make cassandra-cluster                         # 3 conteneurs + schéma RF=3 (~3 Go de RAM)
docker exec mobility-cassandra-0 nodetool status mobility
MODE=compose make cassandra-tests              # 5 scénarios ONE/QUORUM/ALL
```

## Variables d'environnement

Toutes les valeurs ont un défaut sûr, sauf les mots de passe. Modèle complet : [`.env.example`](../.env.example).
En Kubernetes : valeurs non sensibles dans la ConfigMap `mobility-config`, secrets dans le Secret `mobility-secrets`.

### Communes (ETL + API)

| Variable | Défaut | Description |
|---|---|---|
| `APP_ENV` | `development` | Environnement (`development`, `production`) |
| `APP_VERSION` | `dev` | Version affichée (injectée par le pipeline : `1.0.<build>-<sha>`) |
| `LOG_LEVEL` | `INFO` | Niveau de logs |
| `POSTGRES_HOST` / `POSTGRES_PORT` | `localhost` / `5432` | Serveur PostgreSQL |
| `POSTGRES_DB` | `mobility` | Base |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | — | **Secret** |
| `DATABASE_URL` | — | URL SQLAlchemy complète (prioritaire, optionnelle) |
| `CASSANDRA_ENABLED` | `true` | Active l'historisation / la lecture d'historique |
| `CASSANDRA_CONTACT_POINTS` | `localhost` | Nœuds séparés par des virgules |
| `CASSANDRA_PORT` | `9042` | Port CQL |
| `CASSANDRA_KEYSPACE` | `mobility` | Keyspace |
| `CASSANDRA_DATACENTER` | `datacenter1` | DC local (`dc1` en Kubernetes) |
| `CASSANDRA_REPLICATION_FACTOR` | `1` | RF à la création du keyspace (`3` en Kubernetes) |
| `CASSANDRA_WRITE_CONSISTENCY` | `QUORUM` | Niveau de cohérence des écritures |
| `CASSANDRA_READ_CONSISTENCY` | `ONE` | Niveau de cohérence des lectures |
| `CASSANDRA_HISTORY_TTL_SECONDS` | `259200` | Rétention de l'historique (3 jours) |
| `CASSANDRA_USERNAME` / `CASSANDRA_PASSWORD` | vide | Authentification (si activée) — **secret** |

### ETL

| Variable | Défaut | Description |
|---|---|---|
| `ETL_INTERVAL_SECONDS` | `300` | Période entre deux snapshots |
| `ETL_METRICS_PORT` | `9100` | Port HTTP des métriques Prometheus |
| `ETL_REFERENCE_REFRESH_MINUTES` | `60` | Rafraîchissement des stations, zones et tarifs Dott |
| `DOTT_GBFS_DISCOVERY_URL` | flux Dott Paris | Point d'entrée GBFS |
| `WEATHER_URL` | Open-Meteo | API météo |
| `WEATHER_LATITUDE` / `WEATHER_LONGITUDE` | `48.8566` / `2.3522` | Coordonnées (Paris) |
| `HTTP_TIMEOUT_SECONDS` | `20` | Timeout HTTP |
| `HTTP_MAX_RETRIES` | `3` | Retries avec backoff exponentiel |

### API

| Variable | Défaut | Description |
|---|---|---|
| `API_CORS_ORIGINS` | `http://localhost:5173` | Origines autorisées (vide en prod : même origine via nginx) |

### Dashboard (conteneur nginx)

| Variable | Défaut | Description |
|---|---|---|
| `API_UPSTREAM` | `http://api:8000` | Adresse de l'API pour le proxy `/api` (FQDN en Kubernetes) |
| `VITE_API_PROXY` | `http://localhost:8000` | Cible du proxy en développement (`npm run dev`) |

### Outillage

| Fichier | Variables |
|---|---|
| GitHub Actions | Secrets `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` ; variables `DOCKERHUB_NAMESPACE`, `DEPLOY_ENABLED`, `K8S_OVERLAY` (voir [ci-cd.md](ci-cd.md)) |
| `infra/ci/.env` | `SONAR_DB_PASSWORD` du SonarQube local optionnel |
| Scripts K8s | `NAMESPACE` (défaut `mobility`), `DOCKERHUB_NAMESPACE`, `KUBECONFIG` |
