# Démonstration et preuves à fournir

## Avant la vidéo

- [ ] Fork à jour sur GitHub (branche de travail `dev` + `main`), dépôt accessible au formateur
- [ ] GitHub Actions : un run **complet et vert** sur `dev` (toutes les étapes, y compris déploiement)
- [ ] SonarQube : Quality Gate **Passed**, couverture ≥ 80 % visible (résumé du run GitHub Actions)
- [ ] Docker Hub : 3 dépôts publics avec les tags `1.0.<run>-<sha>` et `sha-<sha>`
- [ ] K3s : `scripts/verify-deployment.sh` vert, dashboard accessible depuis l'extérieur
- [ ] Cassandra : rapport des 5 scénarios exécuté **sur le serveur** et versionné dans `docs/cassandra-results/`
- [ ] Grafana : dashboard technique alimenté (laisser tourner l'ETL au moins 1 h pour les courbes)

## Captures à placer dans `docs/images/` (et à référencer dans le README)

| Capture | Où |
|---|---|
| Dashboard : vue générale, filtre « Critiques < 20 % », fiche véhicule | navigateur |
| GitHub Actions : graphe des jobs d'un run complet, logs des tests | onglet *Actions* du dépôt |
| SonarQube : tableau Quality Gate *Passed* du résumé du run (et page du projet sur le SonarQube local) | GitHub Actions / SonarQube |
| Docker Hub : liste des tags d'une image | hub.docker.com |
| `kubectl -n mobility get pods,svc,pvc -o wide` | terminal |
| `nodetool status mobility` (3 × UN, 100 % effective) | terminal |
| Grafana : dashboard *Supervision technique* | Grafana |
| Prometheus : *Targets* (toutes UP) | Prometheus |

## Déroulé proposé (10 min)

| Minute | Séquence | À montrer |
|---|---|---|
| 0:00 – 1:00 | Présentation | Problématique (flotte Dott temps réel), schéma d'architecture du README |
| 1:00 – 2:30 | Dashboard métier | Carte colorée, KPIs, graphiques, **filtre < 20 %**, liste des critiques, fiche véhicule avec historique Cassandra, dernière ingestion |
| 2:30 – 3:30 | Données | ETL (logs d'un run : bruts / valides / rejets), règles de nettoyage, PostgreSQL vs Cassandra |
| 3:30 – 4:45 | Qualité | `make test` (couverture), SonarQube (Quality Gate Passed), règle bloquante du pipeline |
| 4:45 – 6:15 | CI/CD | Push sur `dev` → run GitHub Actions en direct (ou run récent), jobs, SonarQube éphémère, publication Docker Hub (tags) |
| 6:15 – 7:30 | Kubernetes | URL publique, `kubectl get pods,svc,pvc`, rolling update, `scripts/rollback.sh --list` / `--to-tag` |
| 7:30 – 9:15 | Cassandra | StatefulSet 3 nœuds + PVC, `nodetool status`, keyspace RF=3, **RF vs CL**, extrait du rapport des 5 scénarios (ALL échoue à 2/3, QUORUM à 1/3, lecture obsolète en ONE) |
| 9:15 – 10:00 | Monitoring | Grafana (disponibilité, ressources, Cassandra), différence métier / technique, conclusion |

## Commandes de démonstration

```bash
# Kubernetes
kubectl -n mobility get pods,svc,pvc -o wide
kubectl -n mobility get statefulset cassandra
kubectl -n mobility exec cassandra-0 -- nodetool status mobility
kubectl -n mobility exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE mobility" | head -3
kubectl -n mobility rollout history deployment/mobility-api

# Cassandra : démonstration éclair (un nœud en panne)
kubectl -n mobility scale statefulset cassandra --replicas=2
kubectl -n mobility exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_probe LIMIT 1;"     # échoue
kubectl -n mobility exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; SELECT * FROM mobility.consistency_probe LIMIT 1;"  # réussit
kubectl -n mobility scale statefulset cassandra --replicas=3

# API
curl "http://<serveur>/api/vehicles?battery_max=20&sort=battery_asc&limit=5"
curl "http://<serveur>/api/health/ready"
```
