# Manifests Kubernetes

| Dossier | Contenu |
|---|---|
| `base/` | Application : PostgreSQL (StatefulSet), **Cassandra (StatefulSet 3 réplicas, PVC par pod, service headless, Job de schéma RF=3)**, ETL, API, dashboard, Ingress Traefik, NetworkPolicies, PDB |
| `monitoring/` | Prometheus, Grafana, kube-state-metrics, node-exporter, postgres-exporter |
| `overlays/prod` | Serveur K3s : base + monitoring |
| `overlays/rpi` | Raspberry Pi 5 (8 Go, arm64) : base + monitoring, Cassandra heap 512 Mo, 1 réplique API/dashboard |
| `overlays/local` | Cluster de test (ressources réduites) |
| `secret.example.yaml` | Modèle de Secret — les vrais Secrets sont créés par `scripts/create-k8s-secrets.sh` |

Déploiement : `DOCKERHUB_NAMESPACE=<compte> scripts/deploy.sh <tag> [prod|rpi|local]`
(images versionnées, attente des rollouts, rollback automatique). Voir [docs/deployment.md](../docs/deployment.md).

Rendu sans appliquer :

```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone k8s/overlays/prod
```
