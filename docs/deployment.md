# Déploiement Kubernetes (K3s)

## Cible

Serveur personnel Linux (Ubuntu/Debian) exposé sur Internet, K3s mono-nœud.

| Ressource | Minimum | Conseillé |
|---|---|---|
| CPU | 4 vCPU | 6+ |
| RAM | 12 Go | 16 Go (3 × Cassandra à 2–2,5 Go + application + Jenkins + SonarQube) |
| Disque | 40 Go SSD | 80 Go |

> Le cluster de test du projet a été validé sur un K3s v1.31 conteneurisé (6 Go de RAM, overlay `local`) :
> déploiement initial, mises à jour, rollback automatique et manuel, scénarios Cassandra.

## Manifests

```text
k8s/
├── base/                     Socle applicatif (namespace « mobility »)
│   ├── config/configmap.yaml     configuration non sensible
│   ├── postgres/                 StatefulSet + PVC 2 Gi + Service
│   ├── cassandra/                StatefulSet 3 réplicas + PVC 5 Gi/pod, Service headless,
│   │                             PodDisruptionBudget, Job de schéma (RF=3)
│   ├── api/                      Deployment ×2 + Service + PDB
│   ├── etl/                      Deployment ×1 (Recreate) + Service métriques
│   ├── frontend/                 Deployment ×2 + Service
│   ├── ingress.yaml              Traefik → dashboard
│   └── network-policies.yaml     accès restreint aux bases
├── monitoring/               Prometheus (+RBAC, PVC), Grafana, kube-state-metrics,
│                             node-exporter, postgres-exporter (configs = dossier monitoring/)
├── overlays/
│   ├── prod/                 base + monitoring
│   └── local/                idem, ressources réduites (poste de dev / k3d)
└── secret.example.yaml       modèle de Secret (jamais rempli dans Git)
```

Bonnes pratiques appliquées à chaque workload :

| Pratique | Mise en œuvre |
|---|---|
| Probes | `startupProbe`, `readinessProbe` (API : `/api/health/ready` = PostgreSQL joignable), `livenessProbe` |
| Ressources | `requests` / `limits` CPU et mémoire sur tous les conteneurs |
| Redémarrage | `restartPolicy: Always` (défaut des Deployments/StatefulSets), `OnFailure` pour le Job de schéma |
| Mises à jour | RollingUpdate `maxSurge 1 / maxUnavailable 0` + `preStop` (zéro interruption mesurée : 45/45 requêtes OK pendant un rollout), `Recreate` pour l'ETL (pas d'ingestion concurrente), `revisionHistoryLimit: 10` |
| Sécurité | non-root, `readOnlyRootFilesystem`, `capabilities: drop ALL`, `seccompProfile RuntimeDefault`, pas de token de service monté, NetworkPolicies |
| Disponibilité | PodDisruptionBudgets (Cassandra : 1 nœud max indisponible ; API : 1 pod min) |
| Traçabilité | label `app.kubernetes.io/version` = tag, annotation `kubernetes.io/change-cause` = tag + commit + date |

## 1. Préparer le serveur

```bash
# Sur le serveur
git clone https://github.com/<votre-compte>/efrei-real-time-urban-mobility-starter.git urban-mobility
cd urban-mobility
sudo PUBLIC_IP=<ip-publique> bash infra/k3s/install-k3s.sh
```

Le script installe K3s (Traefik + stockage `local-path` inclus), règle les paramètres noyau
recommandés pour Cassandra et produit un kubeconfig distant `/root/k3s-jenkins.yaml` (à copier dans
`infra/ci/secrets/kubeconfig` pour Jenkins — **jamais dans Git**).

Pare-feu : ouvrir 80 (dashboard) ; 30300 (Grafana) ; restreindre 6443 (API Kubernetes) et 30090
(Prometheus) au réseau d'administration.

## 2. Créer les secrets (une fois)

```bash
scripts/create-k8s-secrets.sh
```

Crée `mobility-secrets` (utilisateur / mot de passe PostgreSQL) et `grafana-admin` avec des mots de passe
**aléatoires**, sans les afficher ni les écrire sur disque. Lecture ponctuelle :

```bash
kubectl -n mobility get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d
```

## 3. Déployer

Automatiquement par GitHub Actions (job *Déploiement K3s*, runner auto-hébergé, voir [ci-cd.md](ci-cd.md#runner-auto-hébergé-pour-le-déploiement)) ou Jenkins (stage *Déploiement Kubernetes*), ou à la main :

```bash
export DOCKERHUB_NAMESPACE=<compte-docker-hub>
scripts/deploy.sh 1.0.42-a1b2c3d4            # overlay prod par défaut
```

`deploy.sh` :

1. vérifie l'accès au cluster et la présence des Secrets ;
2. génère un overlay éphémère : images `<compte>/mobility-*:<tag>`, label de version, change-cause ;
3. rend les manifests (`kubectl kustomize`) et les applique ;
4. recrée le Job de schéma Cassandra (idempotent) ;
5. attend PostgreSQL, les 3 nœuds Cassandra, le Job de schéma, puis chaque Deployment ;
6. **en cas d'échec d'un rollout, exécute `kubectl rollout undo` et sort en erreur** (le pipeline échoue).

Premier déploiement : ~6 min (démarrage séquentiel des 3 nœuds Cassandra). Mises à jour : ~1 min.

## 4. Vérifier

```bash
scripts/verify-deployment.sh
```

Affiche pods, services, endpoints, PVC et ingress ; échoue si un pod n'est pas prêt ou si Cassandra ne
compte pas 3 nœuds `UN` ; exécute le smoke test (dashboard, santé, readiness, KPIs, filtre < 20 %,
ingestion, historique Cassandra).

Commandes utiles :

```bash
kubectl -n mobility get pods,svc,pvc,endpointslices -o wide
kubectl -n mobility exec cassandra-0 -- nodetool status mobility
kubectl -n mobility logs deploy/mobility-etl -f
kubectl -n mobility rollout history deployment/mobility-api
```

## Accès de démonstration

| Service | URL |
|---|---|
| Dashboard | `http://<ip-du-serveur>/` |
| API (Swagger) | `http://<ip-du-serveur>/api/docs` |
| Grafana | `http://<ip-du-serveur>:30300` (identifiants : Secret `grafana-admin`) |
| Prometheus | `http://<ip-du-serveur>:30090` (accès restreint) |

## Mise à jour

Chaque push sur `dev`/`main` déclenche le pipeline : tests → Quality Gate → images
`1.0.<build>-<sha>` → `deploy.sh <tag>`. Kubernetes remplace les pods progressivement (`maxUnavailable: 0`) ;
les nouveaux pods ne reçoivent du trafic qu'une fois `ready`.

Mise à jour manuelle d'un seul composant :

```bash
kubectl -n mobility set image deployment/mobility-api api=<compte>/mobility-api:<tag>
kubectl -n mobility annotate deployment/mobility-api kubernetes.io/change-cause="manual <tag>" --overwrite
kubectl -n mobility rollout status deployment/mobility-api
```

## Rollback

### Automatique

Si un Deployment n'atteint pas l'état prêt dans le délai (`ROLLOUT_TIMEOUT`, 300 s par défaut),
`deploy.sh` annule le rollout de ce Deployment. Testé avec une image inexistante : les anciens pods
sont restés en service (aucune interruption), les 3 Deployments sont revenus à la version précédente, le
script a retourné le code 1.

### Manuel

```bash
scripts/rollback.sh --list                  # historique : révision → « deploy <tag> (commit <sha>) <date> »
scripts/rollback.sh --to-tag 1.0.41-9f8e7d6c # retour à une version précise (recommandé)
scripts/rollback.sh                         # retour à la révision précédente
APPS="mobility-api" scripts/rollback.sh     # un seul composant
scripts/verify-deployment.sh                # contrôle après rollback
```

Exemple réel (cluster de test, sortie condensée) :

```text
$ APPS=mobility-api scripts/rollback.sh --list
REVISION  CHANGE-CAUSE
1         deploy local (commit test0001) 2026-12-04T10:16:33Z
2         deploy v2 (commit test0002) 2026-12-04T10:23:33Z
4         deploy broken (commit badc0de) 2026-12-04T10:26:42Z
5         deploy v3 (commit test0003) 2026-12-04T10:26:13Z
$ scripts/rollback.sh --to-tag v2
==> mobility-api (actuel : local/mobility-api:v3)   → local/mobility-api:v2
==> mobility-etl (actuel : local/mobility-etl:v3)   → local/mobility-etl:v2
==> mobility-frontend (actuel : ...:v3)             → local/mobility-frontend:v2
```

> Après un rollback automatique, la « révision précédente » est la version défaillante : préférer
> `--to-tag`. Les schémas de données sont rétro-compatibles (ajouts uniquement, `IF NOT EXISTS`) :
> PostgreSQL et Cassandra ne sont pas concernés par le retour arrière applicatif.

Équivalent depuis la CI : relancer un run GitHub Actions antérieur (*Re-run all jobs*, qui redéploie son tag) ou un build Jenkins (*Rebuild*), ou exécuter
`scripts/rollback.sh --to-tag <tag>` avec le kubeconfig.

## Désinstallation

```bash
kubectl delete namespace mobility        # supprime aussi les PVC (données)
kubectl delete clusterrole,clusterrolebinding -l app.kubernetes.io/part-of=urban-mobility
```
