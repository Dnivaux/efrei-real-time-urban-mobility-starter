# Sécurité

## Gestion des secrets

| Secret | Où il vit | Jamais dans |
|---|---|---|
| Mots de passe locaux | `.env` (ignoré par git), modèle `.env.example` avec `change-me` | dépôt, images |
| PostgreSQL / Grafana (K8s) | Secrets `mobility-secrets`, `grafana-admin` créés sur le cluster par `scripts/create-k8s-secrets.sh` (valeurs aléatoires) | dépôt (seul `k8s/secret.example.yaml` est versionné) |
| Docker Hub, kubeconfig (GitHub Actions) | Secrets GitHub `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `KUBECONFIG` | workflow, logs |
| SonarQube (GitHub Actions) | Mot de passe admin et jeton générés à chaque run, masqués, détruits avec le runner | dépôt, logs |
| Docker Hub, GitHub, SonarQube, kubeconfig (variante Jenkins) | Credentials Jenkins (JCasC lit `infra/ci/.env` et `infra/ci/secrets/kubeconfig`, tous deux ignorés par git) | Jenkinsfile, logs |

- `.gitignore` exclut `.env*` (sauf modèles), `kubeconfig*`, `*.pem`, `*.key`, `k8s/**/secret.yaml`.
- `.dockerignore` exclut `.env*`, `kubeconfig*`, clés, `secrets/`, `.git`, caches, rapports et outillage (`k8s/`, `infra/`, `docs/`) : aucun secret ne peut entrer dans une image.
- Les images ne contiennent aucune valeur sensible : configuration injectée à l'exécution (variables d'environnement).
- GitHub Actions et Jenkins masquent les secrets dans les logs ; `docker login --password-stdin` ; `docker logout` systématique ; `GITHUB_TOKEN` limité à `contents: read`.
- L'ETL n'accepte que des sources HTTPS (`get_json` refuse toute URL en clair, y compris une URL de flux renvoyée par la découverte GBFS).
- Docker Hub : **access token** à portée limitée plutôt que le mot de passe du compte.
- Vérification avant chaque push : `git status` ne doit lister aucun `.env` ni `kubeconfig`.

## Conteneurs

| Mesure | API / ETL | Dashboard |
|---|---|---|
| Image minimale multi-stage | python:3.12-slim (sans outils de build) | nginx-unprivileged alpine |
| Utilisateur non-root | uid 10001 | uid 101 |
| Système de fichiers racine en lecture seule (K8s) | oui (`/tmp` en emptyDir) | oui (`/tmp`, `conf.d` en emptyDir) |
| Capabilities | toutes retirées | toutes retirées |
| Escalade de privilèges | interdite | interdite |
| Scan de vulnérabilités | Trivy (CRITICAL bloquant) | Trivy |

En-têtes HTTP du dashboard : `Content-Security-Policy` (tuiles OpenFreeMap uniquement), `X-Frame-Options:
DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy` ; version nginx masquée.

## API

- Lecture seule (GET), CORS restreint aux origines configurées (vide en production : même origine).
- Paramètres validés et bornés (Pydantic : plages, longueurs, listes autorisées), recherche par préfixe
  échappée, requêtes SQL paramétrées (SQLAlchemy Core), identifiants CQL validés.
- Erreurs 500 renvoyées en JSON générique, sans trace.

## Cluster

- NetworkPolicies : PostgreSQL accessible uniquement par l'API, l'ETL et l'exporter ; Cassandra
  uniquement par ses pairs, l'API, l'ETL et les Jobs de schéma / tests.
- Pas de token de ServiceAccount monté dans les pods applicatifs ; RBAC minimal (lecture seule) pour
  Prometheus et kube-state-metrics.
- kubeconfig en `600`, API Kubernetes (6443) et Prometheus à restreindre au réseau d'administration.

## Analyse statique

Ruff inclut les règles **bandit** (`S`) ; SonarQube exige une note A en sécurité et 100 % des
Security Hotspots revus (Quality Gate).
