# Pipeline CI/CD

Le pipeline tourne sur **GitHub Actions** ([`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml)),
à la place de Jenkins, avec l'accord de l'enseignant. Les runners hébergés par GitHub testent, analysent,
construisent et publient ; un runner **auto-hébergé sur le Raspberry Pi** déploie sur le cluster K3s.

## Déroulement

```mermaid
flowchart LR
  A[Python<br/>ruff · pytest] --> C
  B[React<br/>tsc · vitest] --> C
  C[SonarQube éphémère<br/>analyse] --> D{Quality Gate}
  D -- échec --> X[[Pipeline stoppé]]
  D -- OK --> E[Build ×3<br/>api · etl · frontend]
  E --> F[Scan Trivy]
  F --> G[Docker Hub<br/>amd64 + arm64]
  G --> H[Déploiement K3s<br/>runner du Raspberry Pi]
  H --> I[Vérification<br/>pods · Cassandra · smoke test]
  H -- rollout KO --> R[[Rollback automatique]]
```

| Job | Actions | Échec si |
|---|---|---|
| **Python — lint et tests** | `ruff check`, `ruff format --check`, pytest (JUnit + `coverage.xml`, seuil 80 %) | style, test KO, couverture < 80 % |
| **React — typage et tests** | `tsc -b`, vitest (lcov, sonar-report, junit) | erreur de type, test KO |
| **SonarQube — analyse et Quality Gate** | démarre un SonarQube Community **dans le runner**, le configure avec `setup-quality-gate.sh`, lance `sonar-scanner` avec `sonar.qualitygate.wait=true`, publie les conditions dans le résumé du run | **Quality Gate ≠ Passed** |
| **Image mobility-api / -etl / -frontend** (matrice) | `docker build`, tags `1.0.<run>-<sha8>` et `sha-<sha8>`, scan Trivy (CVE critiques corrigeables) ; sur `dev` / `main` : `docker buildx build --push` **multi-architecture** `linux/amd64,linux/arm64` (QEMU) puis scan Trivy de la variante arm64 | build, CVE critique, push |
| **Déploiement K3s et vérification** | sur le runner du Pi : `scripts/deploy.sh <tag> rpi` (rollback automatique) puis `scripts/verify-deployment.sh` | rollout ou vérification KO |

Déclencheurs : `push` sur `dev` / `main` (pipeline complet), `pull_request` vers `dev` / `main` (tests,
analyse et build **sans** publication), `workflow_dispatch` (lancement manuel, options `deploy` et
`skip_trivy`). Les analyses de PR obsolètes sont annulées ; une publication ou un déploiement ne l'est jamais.

### SonarQube éphémère (sans SonarCloud)

Les runners GitHub n'atteignent pas un SonarQube installé sur le réseau local. Le job démarre donc
`sonarqube:25.1.0.102122-community` (la même version que le SonarQube local de `infra/ci`) dans le runner, attend l'état `UP`,
remplace le mot de passe `admin` par une valeur aléatoire propre au run (masquée dans les logs), crée le
projet et la Quality Gate « Urban Mobility », génère un jeton d'analyse jetable puis lance l'analyse.
Le scanner attend le verdict de la Quality Gate : si elle échoue, le job échoue et **aucune image n'est
construite ni publiée**. Le tableau des conditions et des mesures (couverture, duplication, bugs,
vulnérabilités, hotspots) apparaît dans le résumé du run — c'est la capture à fournir pour SonarQube.
Pour consulter le détail dans l'interface, lancer la même analyse sur le SonarQube local
(voir *SonarQube local* plus bas).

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
| `DEPLOY_ENABLED` | Variable | `true` quand le runner du Pi est installé | Active le job de déploiement |
| `K8S_OVERLAY` | Variable (optionnelle) | overlay Kustomize, `rpi` par défaut (`prod` pour un serveur 16 Go) | Déploiement |

Le jeton Docker Hub passe par `docker login --password-stdin` ; GitHub masque les secrets dans les logs.
Le `GITHUB_TOKEN` est limité à `contents: read`.

> Ce dépôt a deux remotes (`origin` = fork, `upstream` = dépôt de référence) : `gh variable` et `gh secret`
> visent `upstream` par défaut. Toujours préciser `-R <compte>/efrei-real-time-urban-mobility-starter`.

### Runner auto-hébergé pour le déploiement

Le cluster K3s tourne sur un Raspberry Pi 5 derrière une box : les runners GitHub ne peuvent pas
l'atteindre. Un runner **installé sur le Pi** exécute donc le job de déploiement. Il ouvre lui-même la
connexion vers GitHub : aucun port entrant, et l'accès au cluster ne quitte jamais le Pi. Tant que
`DEPLOY_ENABLED` n'est pas à `true`, le job est ignoré et le pipeline s'arrête, au vert, après Docker Hub.

Sur le Pi (K3s installé par `infra/k3s/prepare-rpi.sh`, voir [deployment.md](deployment.md)) :

```bash
# 1. Accès au cluster pour l'utilisateur du runner
mkdir -p ~/.kube && sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown "$USER": ~/.kube/config && chmod 600 ~/.kube/config

# 2. Secrets Kubernetes (une fois)
scripts/create-k8s-secrets.sh

# 3. Runner : Settings → Actions → Runners → New self-hosted runner → Linux / ARM64,
#    copier les commandes de téléchargement, puis configurer AVEC le label k3s :
mkdir -p ~/actions-runner && cd ~/actions-runner
./config.sh --url https://github.com/<compte>/efrei-real-time-urban-mobility-starter --token <jeton> --labels k3s
echo "KUBECONFIG=$HOME/.kube/config" >> .env      # un service ne lit pas ~/.bashrc
sudo ./svc.sh install "$USER" && sudo ./svc.sh start
```

Puis `gh variable set DEPLOY_ENABLED --body true -R <compte>/efrei-real-time-urban-mobility-starter`
et un push sur `dev`.

| Symptôme | Cause | Correction |
|---|---|---|
| Job « Déploiement » bloqué sur *Waiting for a runner* | runner sans le label `k3s` | ajouter le label (`gh api -X POST repos/<compte>/<dépôt>/actions/runners/<id>/labels -f 'labels[]=k3s'`) **puis redémarrer le service** : le runner ne relit ses labels qu'au démarrage |
| Job ignoré (*skipped*) | `DEPLOY_ENABLED` absent | créer la variable |
| `Secret mobility-secrets absent` | secrets non créés | `scripts/create-k8s-secrets.sh` sur le Pi |

Le job utilise l'environnement GitHub `k3s` : on peut y exiger une approbation manuelle avant chaque
déploiement (*Settings → Environments → k3s → Required reviewers*). Dépôt public : activer *Settings →
Actions → General → Require approval for all external contributors*, pour qu'une PR de fork ne puisse
pas exécuter de code sur le Pi.

## Images Docker

| Image | Dockerfile | Base | Utilisateur |
|---|---|---|---|
| `<compte>/mobility-api` | `backend/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-etl` | `data_pipeline/Dockerfile` | python:3.12-slim (multi-stage) | 10001 (non-root) |
| `<compte>/mobility-frontend` | `frontend/Dockerfile` | node:22-alpine → nginx-unprivileged | 101 (non-root) |

Tags publiés : `1.0.<build>-<sha8>` (version traçable) et `sha-<sha8>` (commit), chacun sous forme d'index
multi-architecture (amd64 + arm64) : le Raspberry Pi tire automatiquement la variante arm64. Aucune image `latest`
n'est déployée : Kubernetes référence toujours un tag immuable. Chaque image porte les labels
`org.opencontainers.image.version` et `org.opencontainers.image.revision`.

Images publiées :
[dnivaux/mobility-api](https://hub.docker.com/r/dnivaux/mobility-api/tags) · [dnivaux/mobility-etl](https://hub.docker.com/r/dnivaux/mobility-etl/tags) · [dnivaux/mobility-frontend](https://hub.docker.com/r/dnivaux/mobility-frontend/tags)
(premier déploiement sur le Pi : tag `1.0.4-bb67881d`).

Vérification sur un environnement distinct :

```bash
docker run --rm -p 8000:8000 -e POSTGRES_HOST=... <compte>/mobility-api:<tag>
docker inspect <compte>/mobility-api:<tag> --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}'
```

## SonarQube local (optionnel)

Pour parcourir une analyse dans l'interface SonarQube (la CI n'en a pas besoin) :

```bash
cd infra/ci
cp .env.example .env && nano .env                  # SONAR_DB_PASSWORD
docker compose up -d                               # http://localhost:9000 (admin/admin → à changer)
SONAR_ADMIN_PASSWORD=<nouveau-mot-de-passe> ./sonarqube/setup-quality-gate.sh
cd ../.. && export SONAR_HOST_URL=http://localhost:9000 SONAR_TOKEN=<jeton affiché> && make sonar
```

## Flux Git conseillé

`feature/*` → PR vers `dev` (pipeline sans publication) → merge `dev` (pipeline complet + déploiement)
→ `main` pour les versions de rendu. La gestion du dépôt (fork, branches, commits, push) reste manuelle.
