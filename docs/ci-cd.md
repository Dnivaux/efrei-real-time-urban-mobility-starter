# Pipeline CI/CD

Le pipeline principal tourne sur **GitHub Actions** ([`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml)),
avec l'accord de l'enseignant. Le [`Jenkinsfile`](../Jenkinsfile) et l'usine `infra/ci/` (Jenkins + SonarQube)
restent fournis comme variante auto-hébergée : ils exécutent exactement les mêmes étapes, avec la même
Quality Gate (même script [`setup-quality-gate.sh`](../infra/ci/sonarqube/setup-quality-gate.sh)).

## Pipeline principal : GitHub Actions

```mermaid
flowchart LR
  A[Python<br/>ruff · pytest] --> C
  B[React<br/>tsc · vitest] --> C
  C[SonarQube éphémère<br/>analyse] --> D{Quality Gate}
  D -- échec --> X[[Pipeline stoppé]]
  D -- OK --> E[Build ×3<br/>api · etl · frontend]
  E --> F[Scan Trivy]
  F --> G[Docker Hub<br/>dev / main]
  G --> H[Déploiement K3s<br/>runner du serveur]
  H --> I[Vérification<br/>pods · Cassandra · smoke test]
  H -- rollout KO --> R[[Rollback automatique]]
```

| Job | Actions | Échec si |
|---|---|---|
| **Python — lint et tests** | `ruff check`, `ruff format --check`, pytest (JUnit + `coverage.xml`, seuil 80 %) | style, test KO, couverture < 80 % |
| **React — typage et tests** | `tsc -b`, vitest (lcov, sonar-report, junit) | erreur de type, test KO |
| **SonarQube — analyse et Quality Gate** | démarre un SonarQube Community **dans le runner**, le configure avec `setup-quality-gate.sh`, lance `sonar-scanner` avec `sonar.qualitygate.wait=true`, publie les conditions dans le résumé du run | **Quality Gate ≠ Passed** |
| **Image mobility-api / -etl / -frontend** (matrice) | `docker build`, tags `1.0.<run>-<sha8>` et `sha-<sha8>`, scan Trivy (CVE critiques corrigeables), `docker push` sur `dev` / `main` | build, CVE critique, push |
| **Déploiement K3s et vérification** | `scripts/deploy.sh <tag>` (rollback automatique) puis `scripts/verify-deployment.sh` | rollout ou vérification KO |

Déclencheurs : `push` sur `dev` / `main` (pipeline complet), `pull_request` vers `dev` / `main` (tests,
analyse et build **sans** publication), `workflow_dispatch` (lancement manuel, options `deploy` et
`skip_trivy`). Les analyses de PR obsolètes sont annulées ; une publication ou un déploiement ne l'est jamais.

### SonarQube éphémère (sans SonarCloud)

Les runners GitHub n'atteignent pas un SonarQube installé sur le réseau local. Le job démarre donc
`sonarqube:25.1.0.102122-community` (la même version que `infra/ci`) dans le runner, attend l'état `UP`,
remplace le mot de passe `admin` par une valeur aléatoire propre au run (masquée dans les logs), crée le
projet et la Quality Gate « Urban Mobility », génère un jeton d'analyse jetable puis lance l'analyse.
Le scanner attend le verdict de la Quality Gate : si elle échoue, le job échoue et **aucune image n'est
construite ni publiée**. Le tableau des conditions et des mesures (couverture, duplication, bugs,
vulnérabilités, hotspots) apparaît dans le résumé du run — c'est la capture à fournir pour SonarQube.
Pour consulter le détail dans l'interface, lancer la même analyse sur le SonarQube local (`make sonar`
ou le pipeline Jenkins).

Comme l'instance est neuve à chaque run, il n'y a pas d'historique : SonarQube ignore les conditions
« nouveau code » à la première analyse et applique les conditions sur le **code global** (couverture
≥ 80 %, duplication ≤ 3 %, notes A, 100 % des hotspots revus).

### Secrets et variables GitHub (aucune valeur dans le dépôt)

*Settings → Secrets and variables → Actions* :

| Nom | Type | Contenu | Utilisé par |
|---|---|---|---|
| `DOCKERHUB_USERNAME` | Secret | identifiant Docker Hub | Publication |
| `DOCKERHUB_TOKEN` | Secret | **access token** Docker Hub (Read & Write) | Publication |
| `DOCKERHUB_NAMESPACE` | Variable | compte Docker Hub qui reçoit les images | Build, publication, déploiement |
| `KUBECONFIG` | Secret (optionnel) | kubeconfig du cluster K3s ; à défaut, celui du runner | Déploiement |
| `DEPLOY_ENABLED` | Variable | `true` quand le runner du serveur est installé | Active le job de déploiement |

Le jeton Docker Hub passe par `docker login --password-stdin` ; GitHub masque les secrets dans les logs.
Le `GITHUB_TOKEN` est limité à `contents: read`.

### Runner auto-hébergé pour le déploiement

Le cluster K3s est sur le réseau du serveur : seul un runner installé **sur le serveur** peut l'atteindre.
Tant que `DEPLOY_ENABLED` n'est pas à `true`, le job de déploiement est ignoré et le pipeline s'arrête,
au vert, après la publication Docker Hub.

1. *Settings → Actions → Runners → New self-hosted runner* (Linux), suivre les commandes affichées sur le
   serveur et ajouter le label **`k3s`** lors du `./config.sh` (`--labels k3s`).
2. Installer le runner comme service : `sudo ./svc.sh install && sudo ./svc.sh start`.
3. Donner l'accès au cluster : soit `~/.kube/config` de l'utilisateur du runner (copie de
   `/root/k3s-jenkins.yaml` produit par `infra/k3s/install-k3s.sh`), soit le secret `KUBECONFIG`.
4. Créer les Secrets Kubernetes une fois : `scripts/create-k8s-secrets.sh`.
5. Passer la variable `DEPLOY_ENABLED` à `true`, puis pousser sur `dev`.

Le job utilise l'environnement GitHub `k3s` : on peut y exiger une approbation manuelle avant chaque
déploiement (*Settings → Environments → k3s → Required reviewers*).

## Variante Jenkins (usine logicielle auto-hébergée)

### Vue d'ensemble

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

### Étapes du [`Jenkinsfile`](../Jenkinsfile)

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
| **Publication Docker Hub** | `docker login --password-stdin` puis `docker buildx build --push` **multi-architecture** `linux/amd64,linux/arm64` (QEMU, builder `mobility-multiarch`) ; scan Trivy de la variante arm64 déployée sur le Raspberry Pi (branches `dev` / `main`) | authentification / push / CVE critique arm64 |
| **Déploiement Kubernetes** | `scripts/deploy.sh <tag> <K8S_OVERLAY>` (paramètre, `rpi` par défaut) : manifests Kustomize, images versionnées, attente des rollouts, **rollback automatique** si échec | rollout KO |
| **Vérification** | `scripts/verify-deployment.sh` : pods, services, endpoints, PVC, 3 nœuds Cassandra UN, smoke test | une vérification KO |

Déclencheurs : job **multibranche** (webhook GitHub + scan toutes les 5 min) et `pollSCM` de secours.
Options : horodatage des logs, timeout 60 min (build arm64 émulé), pas de builds concurrents, conservation des 20 derniers builds.

### Images Docker

| Image | Dockerfile | Base | Utilisateur |
|---|---|---|---|
| `<compte>/mobility-api` | `backend/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-etl` | `data_pipeline/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-frontend` | `frontend/Dockerfile` | node:22-alpine → nginx-unprivileged | 101 (non-root) |

Tags publiés : `1.0.<build>-<sha8>` (version traçable) et `sha-<sha8>` (commit), chacun sous forme d'index
multi-architecture (amd64 + arm64) : le Raspberry Pi tire automatiquement la variante arm64. Aucune image `latest`
n'est déployée : Kubernetes référence toujours un tag immuable. Chaque image porte les labels
`org.opencontainers.image.version` et `org.opencontainers.image.revision`.

Liens Docker Hub (à compléter après le premier push) :
`https://hub.docker.com/r/<compte>/mobility-api` · `.../mobility-etl` · `.../mobility-frontend`.

Vérification sur un environnement distinct :

```bash
docker run --rm -p 8000:8000 -e POSTGRES_HOST=... <compte>/mobility-api:<tag>
docker inspect <compte>/mobility-api:<tag> --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}'
```

### Credentials Jenkins (aucune valeur dans le dépôt)

| ID | Type | Contenu | Utilisé par |
|---|---|---|---|
| `github-credentials` | Username / Password | utilisateur GitHub + PAT lecture seule | Job multibranche |
| `dockerhub-credentials` | Username / Password | utilisateur Docker Hub + **access token** | Publication |
| `sonarqube-token` | Secret text | jeton d'analyse SonarQube | Analyse |
| `kubeconfig-k3s` | Secret file | kubeconfig du cluster K3s | Déploiement, vérification |

Ces credentials sont créés automatiquement par **JCasC** à partir de variables d'environnement
(`infra/ci/.env`, ignoré par git) et du fichier `infra/ci/secrets/kubeconfig` (ignoré par git).
Jenkins masque leurs valeurs dans les logs ; le token Docker Hub transite par `--password-stdin`.

### Installer l'usine logicielle sur le serveur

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

### Flux Git conseillé

`feature/*` → PR vers `dev` (pipeline sans publication) → merge `dev` (pipeline complet + déploiement)
→ `main` pour les versions de rendu. La gestion du dépôt (fork, branches, commits, push) reste manuelle.
