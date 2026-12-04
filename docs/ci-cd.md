# Pipeline CI/CD (Jenkins)

## Vue d'ensemble

```mermaid
flowchart LR
  A[Checkout] --> B[Préparation<br/>venv + npm ci]
  B --> C[Lint & typage<br/>ruff · tsc]
  C --> D[Tests<br/>pytest · vitest<br/>+ couverture]
  D --> E[Analyse<br/>SonarQube]
  E --> F{Quality Gate}
  F -- échec --> X[[Pipeline stoppé]]
  F -- OK --> G[Build Docker<br/>3 images]
  G --> H[Scan Trivy]
  H --> I[Publication<br/>Docker Hub]
  I --> J[Déploiement K8s<br/>scripts/deploy.sh]
  J --> K[Vérification<br/>pods · Cassandra · smoke test]
  J -- rollout KO --> R[[Rollback automatique]]
```

## Étapes du [`Jenkinsfile`](../Jenkinsfile)

| Stage | Actions | Échec si |
|---|---|---|
| **Checkout** | `checkout scm`, calcul du tag `1.0.<BUILD_NUMBER>-<sha8>` | — |
| **Préparation** | (parallèle) venv Python + `pip install -r requirements-dev.txt` ; `npm ci` | dépendance introuvable |
| **Lint & typage** | (parallèle) `ruff check`, `ruff format --check` ; `tsc -b` | erreur de style / de type |
| **Tests** | (parallèle) pytest (JUnit + coverage.xml, seuil 80 %) ; vitest (lcov, sonar-report, junit) — résultats publiés dans Jenkins | test KO ou couverture < 80 % |
| **Analyse SonarQube** | `sonar-scanner` (version = tag, révision = commit) | erreur d'analyse |
| **Quality Gate** | `waitForQualityGate abortPipeline: true` (webhook) | **Quality Gate ≠ Passed** |
| **Build Docker** | 3 images, chacune taguée `<version>-<sha>` et `sha-<sha>`, labels OCI (version, révision) | build KO |
| **Scan Trivy** | vulnérabilités CRITICAL corrigeables (désactivable : paramètre `SKIP_TRIVY`) | CVE critique |
| **Publication Docker Hub** | `docker login --password-stdin` puis `push` (branches `dev` / `main`) | authentification / push |
| **Déploiement Kubernetes** | `scripts/deploy.sh <tag>` : manifests Kustomize, images versionnées, attente des rollouts, **rollback automatique** si échec | rollout KO |
| **Vérification** | `scripts/verify-deployment.sh` : pods, services, endpoints, PVC, 3 nœuds Cassandra UN, smoke test | une vérification KO |

Déclencheurs : job **multibranche** (webhook GitHub + scan toutes les 5 min) et `pollSCM` de secours.
Options : horodatage des logs, timeout 45 min, pas de builds concurrents, conservation des 20 derniers builds.

## Images Docker

| Image | Dockerfile | Base | Utilisateur |
|---|---|---|---|
| `<compte>/mobility-api` | `backend/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-etl` | `data_pipeline/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-frontend` | `frontend/Dockerfile` | node:22-alpine → nginx-unprivileged | 101 (non-root) |

Tags publiés : `1.0.<build>-<sha8>` (version traçable) et `sha-<sha8>` (commit). Aucune image `latest`
n'est déployée : Kubernetes référence toujours un tag immuable. Chaque image porte les labels
`org.opencontainers.image.version` et `org.opencontainers.image.revision`.

Liens Docker Hub (à compléter après le premier push) :
`https://hub.docker.com/r/<compte>/mobility-api` · `.../mobility-etl` · `.../mobility-frontend`.

Vérification sur un environnement distinct :

```bash
docker run --rm -p 8000:8000 -e POSTGRES_HOST=... <compte>/mobility-api:<tag>
docker inspect <compte>/mobility-api:<tag> --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}'
```

## Credentials Jenkins (aucune valeur dans le dépôt)

| ID | Type | Contenu | Utilisé par |
|---|---|---|---|
| `github-credentials` | Username / Password | utilisateur GitHub + PAT lecture seule | Job multibranche |
| `dockerhub-credentials` | Username / Password | utilisateur Docker Hub + **access token** | Publication |
| `sonarqube-token` | Secret text | jeton d'analyse SonarQube | Analyse |
| `kubeconfig-k3s` | Secret file | kubeconfig du cluster K3s | Déploiement, vérification |

Ces credentials sont créés automatiquement par **JCasC** à partir de variables d'environnement
(`infra/ci/.env`, ignoré par git) et du fichier `infra/ci/secrets/kubeconfig` (ignoré par git).
Jenkins masque leurs valeurs dans les logs ; le token Docker Hub transite par `--password-stdin`.

## Installer l'usine logicielle sur le serveur

```bash
cd infra/ci
cp .env.example .env && nano .env                 # mots de passe, comptes, tokens
sudo cp /root/k3s-jenkins.yaml secrets/kubeconfig # produit par infra/k3s/install-k3s.sh
docker compose up -d --build                      # Jenkins :8081, SonarQube :9000
```

1. Ouvrir SonarQube (http://serveur:9000), se connecter (`admin`/`admin`) et changer le mot de passe.
2. `SONAR_ADMIN_PASSWORD=... ./sonarqube/setup-quality-gate.sh` → crée projet, Quality Gate, webhook et
   affiche un jeton : le placer dans `.env` (`SONAR_TOKEN=`), puis `docker compose up -d jenkins`.
3. Ouvrir Jenkins (http://serveur:8081) : le job multibranche **urban-mobility** est créé par JCasC et
   scanne le fork. Ajouter le webhook GitHub `http://serveur:8081/github-webhook/` (si le serveur est
   joignable depuis Internet ; sinon le scan périodique suffit).
4. Lancer un build sur la branche `dev` → preuve d'exécution complète (captures de la *Stage View*).

## Flux Git conseillé

`feature/*` → PR vers `dev` (pipeline sans publication) → merge `dev` (pipeline complet + déploiement)
→ `main` pour les versions de rendu. La gestion du dépôt (fork, branches, commits, push) reste manuelle.
