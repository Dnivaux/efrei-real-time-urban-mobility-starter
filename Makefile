# =============================================================================
# Raccourcis du projet — `make help` pour la liste.
# =============================================================================
SHELL := /bin/bash
VENV ?= .venv
PY := $(VENV)/bin/python
NPM := npm --prefix frontend
TAG ?= local
OVERLAY ?= prod

.DEFAULT_GOAL := help
.PHONY: help install lint format test test-python test-frontend coverage schemas \
        up down logs smoke build sonar cassandra-cluster cassandra-tests \
        k8s-secrets k8s-deploy k8s-verify k8s-rollback clean

help: ## Affiche cette aide
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## Installe les dépendances Python (venv) et Node
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r requirements-dev.txt
	$(NPM) ci

lint: ## Ruff + vérification TypeScript
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(NPM) run typecheck

format: ## Formate le code Python
	$(VENV)/bin/ruff format .
	$(VENV)/bin/ruff check --fix .

test: test-python test-frontend ## Tous les tests avec couverture

test-python: ## Tests Python (pytest + couverture ≥ 80 %)
	@mkdir -p reports
	$(VENV)/bin/pytest --cov --cov-report=xml --cov-report=term --junitxml=reports/junit-python.xml

test-frontend: ## Tests React (vitest + couverture)
	$(NPM) run coverage

coverage: test ## Alias de test

schemas: ## Régénère database/postgres/schema.sql et database/cassandra/schema.cql
	$(PY) scripts/generate_schemas.py

up: ## Lance la stack locale complète (docker compose)
	docker compose up -d --build

down: ## Arrête la stack locale
	docker compose down

logs: ## Suit les logs de l'ETL et de l'API
	docker compose logs -f etl api

smoke: ## Smoke test de la stack locale
	scripts/smoke-test.sh http://localhost:8080

build: ## Construit les 3 images applicatives (DOCKERHUB_NAMESPACE=..., TAG=...)
	docker build -f backend/Dockerfile       -t $(DOCKERHUB_NAMESPACE)/mobility-api:$(TAG) --build-arg APP_VERSION=$(TAG) .
	docker build -f data_pipeline/Dockerfile -t $(DOCKERHUB_NAMESPACE)/mobility-etl:$(TAG) --build-arg APP_VERSION=$(TAG) .
	docker build -f frontend/Dockerfile      -t $(DOCKERHUB_NAMESPACE)/mobility-frontend:$(TAG) --build-arg APP_VERSION=$(TAG) .

sonar: test ## Analyse SonarQube locale (SONAR_HOST_URL et SONAR_TOKEN requis)
	sed -i.bak 's#^SF:src/#SF:frontend/src/#' frontend/coverage/lcov.info
	sed -i.bak 's#path="src/#path="frontend/src/#' frontend/coverage/sonar-report.xml
	docker run --rm -e SONAR_HOST_URL -e SONAR_TOKEN -v "$$PWD:/usr/src" sonarsource/sonar-scanner-cli:11

cassandra-cluster: ## Démarre un cluster Cassandra 3 nœuds local + schéma RF=3
	docker compose -f docker-compose.cassandra-cluster.yml up -d --wait
	docker exec -i mobility-cassandra-0 cqlsh < database/cassandra/schema.cql

cassandra-tests: ## Joue les 5 scénarios de cohérence (MODE=k8s|compose)
	MODE=$${MODE:-k8s} scripts/cassandra/run-consistency-scenarios.sh

k8s-secrets: ## Crée les Secrets Kubernetes (mots de passe aléatoires)
	scripts/create-k8s-secrets.sh

k8s-deploy: ## Déploie TAG sur Kubernetes (DOCKERHUB_NAMESPACE, OVERLAY=prod|local)
	scripts/deploy.sh $(TAG) $(OVERLAY)

k8s-verify: ## Vérifie pods, services, volumes, Cassandra + smoke test
	scripts/verify-deployment.sh

k8s-rollback: ## Revient à la révision précédente (REVISION=n optionnel)
	scripts/rollback.sh $(REVISION)

clean: ## Supprime les artefacts générés (rapports, couverture, build front, caches)
	rm -rf reports frontend/coverage frontend/dist .pytest_cache .ruff_cache .coverage
