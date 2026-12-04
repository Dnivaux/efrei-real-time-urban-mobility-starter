# Tests, couverture et Quality Gate

## Stratégie

| Niveau | Outil | Périmètre | Volume |
|---|---|---|---|
| Unitaires ETL | pytest | extraction (HTTP simulé), nettoyage Pandas (chaque règle), agrégats, chargements PostgreSQL (SQLite) et Cassandra (session factice), statuts du pipeline, résilience, référentiels (stations, zones, tarifs), HTTPS obligatoire | 56 tests |
| API | pytest + `TestClient` | chaque endpoint, chaque filtre, validation, 404/422/503, mode dégradé Cassandra, reconnexion, métriques, stations / zones / tarifs | 74 tests |
| Transverses | pytest | règles métier, schémas de référence synchronisés avec le code, accès aux bases | 26 tests |
| Front | Vitest + Testing Library | client API, formatage, hooks, composants, carte (MapLibre simulé), calques stationnement / zones, fiches place, zone et tarif, parcours applicatif (filtre < 20 %, fiche véhicule) | 64 tests |
| Bout en bout | `scripts/smoke-test.sh` | dashboard → nginx → API → bases, sur compose et sur K8s | 8 vérifications |
| Résilience Cassandra | `scripts/cassandra/run-consistency-scenarios.sh` | 5 scénarios de panne réels | ~25 vérifications |

Les tests Python n'ont besoin d'aucun service : PostgreSQL est remplacé par SQLite en mémoire (même
SQLAlchemy Core), Cassandra et les API HTTP par des doubles de test.

```bash
make test            # pytest (+ couverture) puis vitest (+ couverture)
make lint            # ruff check + ruff format --check + tsc
```

## Couverture

| Périmètre | Lignes | Branches | Seuil bloquant |
|---|---|---|---|
| Python (`mobility_common`, `data_pipeline/etl`, `backend/app`) | **98,7 %** | 95 % | `fail_under = 80` (pyproject) |
| TypeScript (`frontend/src`) | **97,3 %** | 95,8 % | 80 % lignes/fonctions, 75 % branches (vite.config.ts) |

Rapports produits pour SonarQube :

| Fichier | Contenu |
|---|---|
| `reports/coverage.xml` | Couverture Python (Cobertura) |
| `reports/junit-python.xml` | Résultats pytest |
| `frontend/coverage/lcov.info` | Couverture TypeScript |
| `frontend/coverage/sonar-report.xml` | Résultats Vitest (format Generic Test Execution) |
| `frontend/coverage/junit.xml` | Résultats Vitest (affichés par Jenkins) |

### Exclusions (justifiées)

| Fichier | Raison |
|---|---|
| `frontend/src/main.tsx` | Amorçage React (`createRoot().render`) — exercé par les tests d'`App` |
| `frontend/src/types.ts`, `vite-env.d.ts` | Déclarations de types, aucun code exécutable |
| `data_pipeline/etl/__main__.py` | Point d'entrée d'une ligne |
| Fonctions marquées `# pragma: no cover` | Uniquement le câblage réseau réel (`connect()`, `build_pipeline()`, `build_resources()`, `main()`), validé par le smoke test et le déploiement |
| `tests/`, `*.test.ts(x)`, `frontend/src/test/` | Code de test (déclaré en `sonar.tests`) |

Le dossier `starter/` d'origine n'est pas repris dans ce dépôt (le code a été entièrement restructuré).

## SonarQube

Configuration : [`sonar-project.properties`](../sonar-project.properties) — sources Python + TypeScript,
rapports de couverture et d'exécution des tests, exclusions ci-dessus.

### Quality Gate « Urban Mobility » (bloquant)

Créé par [`infra/ci/sonarqube/setup-quality-gate.sh`](../infra/ci/sonarqube/setup-quality-gate.sh) et
appliqué au projet :

| Condition | Seuil |
|---|---|
| Couverture (code global) | ≥ 80 % |
| Lignes dupliquées (code global) | ≤ 3 % |
| Fiabilité / Sécurité / Maintenabilité | note A |
| Security Hotspots revus | 100 % |
| Couverture du nouveau code | ≥ 80 % |
| Duplication du nouveau code | ≤ 3 % |
| Nouvelles issues | 0 |

Dans GitHub Actions, le job **SonarQube** lance le scanner avec `sonar.qualitygate.wait=true` sur un
SonarQube éphémère configuré par ce script : si le Quality Gate échoue, le pipeline s'arrête **avant**
la construction et la publication des images (voir [ci-cd.md](ci-cd.md#sonarqube-éphémère-sans-sonarcloud)).
Dans la variante Jenkins, le stage **Quality Gate** appelle `waitForQualityGate abortPipeline: true` ;
le webhook SonarQube → Jenkins (`/sonarqube-webhook/`) est créé par le même script.

### Security Hotspots

La condition « 100 % des hotspots revus » est traitée en **supprimant** la cause plutôt qu'en marquant
les hotspots « revus » à la main (un SonarQube éphémère n'en garderait pas la trace). Le seul hotspot
relevé, `python:S5332` (protocole HTTP en clair dans `data_pipeline/etl/http.py`), a été corrigé : la
session ne monte d'adaptateur à retries que pour `https://` et `get_json` refuse toute URL non HTTPS,
y compris une URL de flux renvoyée par la découverte GBFS. Résultat : 0 hotspot, Quality Gate *Passed*.

### Analyse locale

```bash
export SONAR_HOST_URL=http://localhost:9000 SONAR_TOKEN=<jeton>
make sonar
```

## Qualité statique

| Outil | Règles |
|---|---|
| Ruff | pycodestyle, pyflakes, isort, bugbear, pyupgrade, **bandit (S)**, simplify, comprehensions — longueur 100 |
| TypeScript | `strict`, `noUnusedLocals`, `noUnusedParameters` |
| Trivy (pipeline) | Vulnérabilités CRITICAL corrigeables bloquantes sur les 3 images |
