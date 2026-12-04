# Paname Mobility : Real-Time Urban Mobility Intelligence

Plateforme de supervision **en temps réel** de la flotte de vélos et trottinettes **Dott à Paris** :
ingestion GBFS + météo, stockage PostgreSQL / Cassandra (RF=3), API FastAPI, dashboard
cartographique React, chaîne CI/CD GitHub Actions → SonarQube → Docker Hub → Kubernetes (K3s),
supervision Prometheus / Grafana.

> Projet EFREI M2 Data Engineering — module CI/CD. Le dashboard s'inspire de l'ergonomie des
> cartes temps réel parisiennes (carte plein écran sombre, panneaux flottants, codes couleur forts).

```mermaid
flowchart LR
  subgraph Sources
    D[Dott GBFS<br/>free_bike_status]
    W[Open-Meteo]
  end
  subgraph K3s["Cluster Kubernetes (K3s)"]
    E[ETL Python/Pandas<br/>toutes les 5 min]
    P[(PostgreSQL<br/>état courant + agrégats)]
    C[(Cassandra x3<br/>historique RF=3)]
    A[API FastAPI]
    F[Dashboard React<br/>nginx]
    M[Prometheus + Grafana]
  end
  U((Utilisateur))
  D --> E
  W --> E
  E -->|upsert| P
  E -->|QUORUM| C
  P --> A
  C -->|ONE| A
  A --> F
  F --> U
  E -. métriques .-> M
  A -. métriques .-> M
```

## Fonctionnalités

| Domaine | Ce qui est livré |
|---|---|
| **ETL** | Extraction Dott GBFS (`free_bike_status`, `vehicle_types`, `station_information`, `geofencing_zones`, `system_pricing_plans`) + Open-Meteo, nettoyage Pandas (coordonnées hors Paris, doublons, horodatages futurs, batterie normalisée en %, autonomie en km), rapport qualité, reprise sur erreur, métriques Prometheus |
| **Stockage** | PostgreSQL : état courant, référentiels (types, 13 000 places de stationnement, 584 zones réglementées, tarifs), agrégats, météo, journal d'ingestion — Cassandra : historique des snapshots (RF=3, TTL, TWCS) |
| **API** | FastAPI : véhicules filtrés / GeoJSON / détail / historique, stations / zones / tarifs, KPIs, distributions, tendances, météo, santé (`/api/health`, `/api/health/ready`), OpenAPI sur `/api/docs` |
| **Dashboard** | Carte MapLibre (icônes vélo colorées selon batterie < 20 % / 20-40 % / ≥ 40 %), calques places de stationnement (icône éclair) / zones de vitesse / zones interdites, fiche véhicule avec tarif, 8 KPIs, 7 graphiques, filtres batterie / autonomie / disponibilité / type / période, vue « Critiques < 20 % », rafraîchissement auto + date de dernière ingestion, thème clair/sombre |
| **Qualité** | 156 tests Python (couverture 99 %) + 64 tests React (98 % des lignes), Ruff, TypeScript strict, SonarQube + Quality Gate bloquant |
| **CI/CD** | GitHub Actions : Lint → Tests → SonarQube éphémère → Quality Gate → Build → Scan Trivy → Docker Hub (amd64 + arm64) → Déploiement K8s sur Raspberry Pi 5 par runner auto-hébergé → Vérification (rollback auto). GitHub Actions remplace Jenkins avec l'accord de l'enseignant |
| **Kubernetes** | Kustomize : Deployments + probes + ressources, StatefulSets PostgreSQL et **Cassandra 3 nœuds** (PVC par pod, service headless), Job de schéma RF=3, Ingress Traefik, NetworkPolicies, PDB |
| **Monitoring** | Prometheus (découverte des pods, cAdvisor, kube-state-metrics, node-exporter, postgres-exporter, 10 alertes) + dashboard Grafana provisionné |

## Démarrage rapide (local)

Pré-requis : Docker Desktop (≥ 6 Go de RAM alloués), et pour développer : Python 3.12, Node 22.

```bash
cp .env.example .env          # adapter les mots de passe
docker compose up -d --build  # ~3 min au premier lancement (Cassandra)
make smoke                    # vérification de bout en bout
```

| Service | URL |
|---|---|
| Dashboard | http://localhost:8080 |
| API (OpenAPI) | http://localhost:8000/api/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 (identifiants : `.env`) |

Premier snapshot ingéré environ 30 s après le démarrage de l'ETL, puis toutes les 5 minutes.

> ⚠️ **Chemin du dépôt** : clonez le projet dans un dossier **sans `:`** (ex. `~/dev/urban-mobility`).
> Le caractère `:` casse les environnements virtuels Python, `npm run` et les montages Docker.

## Développement

```bash
make install        # venv Python + dépendances Node
make test           # pytest + vitest avec couverture
make lint           # ruff + tsc
cd frontend && npm run dev   # dashboard sur :5173, proxy /api → localhost:8000
```

`make help` liste toutes les commandes (build, sonar, cluster Cassandra local, déploiement K8s, rollback…).

## Organisation du dépôt

```text
├── mobility_common/      Règles métier partagées, configuration, schémas PostgreSQL / Cassandra
├── data_pipeline/        ETL (extract / transform / load / scheduler / métriques) + tests + Dockerfile
├── backend/              API FastAPI (routers, repositories, filtres) + tests + Dockerfile
├── frontend/             Dashboard React + Vite + MapLibre (+ tests Vitest, nginx, Dockerfile)
├── tests/                Tests transverses (règles, schémas de référence)
├── database/             Schémas de référence générés (schema.sql, schema.cql RF=3)
├── k8s/                  Manifests Kustomize : base/, monitoring/, overlays/{local,prod,rpi}
├── monitoring/           Prometheus (compose + k8s, alertes) et Grafana (provisioning, dashboard)
├── .github/workflows/    Pipeline CI/CD GitHub Actions (ci-cd.yml)
├── infra/ci/             Script Quality Gate (utilisé par la CI) + SonarQube local optionnel
├── infra/k3s/            Préparation du Raspberry Pi et installation de K3s
├── scripts/              deploy, verify, rollback, smoke-test, secrets, scénarios Cassandra
├── docs/                 Documentation détaillée (voir ci-dessous)
├── sonar-project.properties
├── docker-compose.yml    Stack locale complète
└── docker-compose.cassandra-cluster.yml   Cluster Cassandra 3 nœuds local
```

## Documentation

| Document | Contenu |
|---|---|
| [Architecture](docs/architecture.md) | Composants, flux de données, choix technologiques |
| [Installation & configuration](docs/installation.md) | Lancement local, variables d'environnement |
| [Pipeline de données](docs/data-pipeline.md) | Sources, règles de nettoyage, règles métier, qualité |
| [API](docs/api.md) | Endpoints, filtres, santé |
| [Dashboard](docs/dashboard.md) | KPIs, graphiques, filtres, cas d'usage < 20 % |
| [Tests & qualité](docs/tests-quality.md) | Stratégie de test, couverture, SonarQube, Quality Gate |
| [CI/CD](docs/ci-cd.md) | GitHub Actions (SonarQube éphémère, secrets, runner sur le Raspberry Pi), images Docker Hub |
| [Déploiement Kubernetes](docs/deployment.md) | K3s, secrets, déploiement, vérification, mise à jour, **rollback** |
| [Cassandra](docs/cassandra.md) | Keyspace, RF vs CL, topologie, **protocole et résultats ONE/QUORUM/ALL** |
| [Monitoring](docs/monitoring.md) | Prometheus, Grafana, alertes, métier vs technique |
| [Sécurité](docs/security.md) | Gestion des secrets, durcissement des conteneurs et du cluster |
| [Démonstration](docs/demo-checklist.md) | Déroulé de la vidéo de 10 minutes et preuves à fournir |

## Correspondance avec le cahier des charges

| Exigence | Où la trouver |
|---|---|
| ETL Dott + météo, nettoyage Pandas | `data_pipeline/etl/`, [docs/data-pipeline.md](docs/data-pipeline.md) |
| PostgreSQL + Cassandra | `mobility_common/db/`, `database/` |
| API REST + health check | `backend/app/`, [docs/api.md](docs/api.md) |
| Dashboard métier interactif | `frontend/`, [docs/dashboard.md](docs/dashboard.md) |
| Tests ≥ 80 % visibles dans SonarQube | `sonar-project.properties`, [docs/tests-quality.md](docs/tests-quality.md) |
| Quality Gate bloquant | `infra/ci/sonarqube/setup-quality-gate.sh`, job *SonarQube* de `.github/workflows/ci-cd.yml` |
| Pipeline CI/CD complet (GitHub Actions à la place de Jenkins, accord de l'enseignant) | `.github/workflows/ci-cd.yml`, [docs/ci-cd.md](docs/ci-cd.md) |
| Images versionnées (version + commit) | job *Image* (`1.0.<run>-<sha>` et `sha-<sha>`) |
| Kubernetes sur serveur distant (Raspberry Pi 5, K3s) | `k8s/overlays/rpi/`, `infra/k3s/`, `scripts/deploy.sh`, [docs/deployment.md](docs/deployment.md) |
| Cassandra StatefulSet 3 nœuds, RF=3 | `k8s/base/cassandra/`, `database/cassandra/schema.cql` |
| 5 scénarios ONE/QUORUM/ALL | `scripts/cassandra/run-consistency-scenarios.sh`, `docs/cassandra-results/` |
| Prometheus + Grafana | `monitoring/`, `k8s/monitoring/`, [docs/monitoring.md](docs/monitoring.md) |
| Aucun secret versionné | `.gitignore`, `*.example`, [docs/security.md](docs/security.md) |
| Procédure de rollback | `scripts/rollback.sh`, [docs/deployment.md](docs/deployment.md#rollback) |

## Origine du code et réutilisation

- Point de départ : le starter kit du cours
  ([efrei-real-time-urban-mobility-starter](https://github.com/Santoudllo/efrei-real-time-urban-mobility-starter)),
  forké puis largement réécrit. Les clients d'extraction Dott GBFS / Open-Meteo
  (`data_pipeline/etl/extract.py`) en sont adaptés (gestion du flux multilingue, erreurs, référentiels).
- Bibliothèques tierces (licences open source) : FastAPI, SQLAlchemy, Pandas, cassandra-driver,
  prometheus_client, React, MapLibre GL, Recharts, react-icons (icônes `MdOutlinePedalBike` et
  `BsFillLightningChargeFill`).
- Données : Dott GBFS (flux public) et Open-Meteo (CC BY 4.0) ; fonds de carte OpenFreeMap / OpenMapTiles /
  © contributeurs OpenStreetMap.
