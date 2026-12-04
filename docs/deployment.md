# Déploiement Kubernetes (K3s)

## Cible

**Raspberry Pi 5 (8 Go)** personnel, K3s mono-nœud (arm64), overlay `k8s/overlays/rpi`. Le cahier des
charges (§5.7) autorise « une distribution légère telle que K3s sur un serveur personnel » : le Pi est une
machine distincte du poste de développement, administrée par SSH, déployée par le pipeline GitHub Actions
et exposée publiquement (voir *Accès de démonstration*).

| Élément | Choix |
|---|---|
| Système | Raspberry Pi OS Lite 64 bits, **démarré sur SSD** (NVMe ou USB 3) |
| K3s | v1.31, mono-nœud, Traefik et stockage `local-path` inclus |
| Images | publiées en **multi-architecture** `linux/amd64` + `linux/arm64` (buildx + QEMU sur les runners GitHub) ; la variante arm64 est scannée par Trivy avant le déploiement |
| Déploiement | runner GitHub Actions auto-hébergé **sur le Pi** (label `k3s`), voir [ci-cd.md](ci-cd.md#runner-auto-hébergé-pour-le-déploiement) |
| Accès distant | Tailscale (SSH, administration) et Tailscale Funnel (URL publique HTTPS) |

Budget mémoire de l'overlay `rpi` (requests ≈ 4,2 Gi, limits ≈ 7,9 Gi, sur ~7,6 Gi disponibles) :

| Composant | Ajustement par rapport à `prod` |
|---|---|
| Cassandra ×3 | heap 512 Mo (au lieu de 1 Go), 1 Gi demandé / 1,5 Gi max par pod, PVC 4 Gi. **Toujours 3 pods distincts, RF=3** |
| API, dashboard | 1 réplique (au lieu de 2) ; PDB de l'API retiré (il bloquerait le drain avec 1 seule réplique) |
| Prometheus | rétention 3 jours, 512 Mi max |

L'overlay `prod` reste disponible pour un serveur x86 de 16 Go (4 vCPU, 40 Go SSD) : mêmes manifests,
ressources complètes (Cassandra 2–2,5 Go par nœud, 2 répliques API et dashboard).

> Le cluster de test du projet a d'abord été validé sur un K3s v1.31 conteneurisé (6 Go de RAM, overlay
> `local`) : déploiement initial, mises à jour, rollback automatique et manuel, scénarios Cassandra.
> Premier déploiement sur le Pi : tag `1.0.4-bb67881d`, 3 nœuds Cassandra `UN`, smoke test 8/8.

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
│   ├── rpi/                  idem, dimensionné pour le Raspberry Pi 5 (8 Go, arm64) — cible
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

## 1. Préparer le Raspberry Pi

```bash
# Sur le Pi (Raspberry Pi OS Lite 64 bits sur SSD, Tailscale installé : tailscale up)
sudo apt update && sudo apt install -y git curl
git clone -b dev https://github.com/<votre-compte>/efrei-real-time-urban-mobility-starter.git ~/urban-mobility
cd ~/urban-mobility
sudo PUBLIC_IP=$(tailscale ip -4) bash infra/k3s/prepare-rpi.sh
# → reboot demandé la première fois : sudo reboot, puis relancer la même commande
```

`prepare-rpi.sh` active le contrôleur cgroup `memory` (désactivé par défaut sur Raspberry Pi OS, requis
par K3s), passe au noyau à pages de 4 Ko (le noyau Pi 5 utilise 16 Ko, mal supporté par certaines images
arm64) et refuse une carte SD (sauf `ALLOW_SD=1`). Il lance ensuite `install-k3s.sh`, qui installe K3s,
règle les paramètres noyau recommandés pour Cassandra et produit un kubeconfig distant
`/root/k3s-remote.yaml` (administration depuis un autre poste — **jamais dans Git**).

Accès `kubectl` pour l'utilisateur (et le runner GitHub) :

```bash
mkdir -p ~/.kube && sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown "$USER": ~/.kube/config && chmod 600 ~/.kube/config
```

Aucun port n'est ouvert sur la box : l'administration passe par Tailscale, le runner GitHub se connecte
en sortie, et seul le dashboard (et Grafana) est publié par Tailscale Funnel. L'API Kubernetes (6443) et
Prometheus restent privés.

> Serveur x86 (overlay `prod`) : `sudo PUBLIC_IP=<ip> bash infra/k3s/install-k3s.sh` directement.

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

Automatiquement par GitHub Actions à chaque push sur `dev` / `main` (job *Déploiement K3s*, exécuté par le
runner du Pi, overlay `rpi` ; voir [ci-cd.md](ci-cd.md#runner-auto-hébergé-pour-le-déploiement)), ou à la
main sur le Pi :

```bash
export DOCKERHUB_NAMESPACE=dnivaux
scripts/deploy.sh 1.0.4-bb67881d rpi         # sans 2e argument : overlay prod
```

`deploy.sh` :

1. vérifie l'accès au cluster et la présence des Secrets ;
2. génère un overlay éphémère : images `<compte>/mobility-*:<tag>`, label de version, change-cause ;
3. rend les manifests (`kubectl kustomize`) et les applique ;
4. recrée le Job de schéma Cassandra (idempotent) ;
5. attend PostgreSQL, les 3 nœuds Cassandra, le Job de schéma, puis chaque Deployment ;
6. **en cas d'échec d'un rollout, exécute `kubectl rollout undo` et sort en erreur** (le pipeline échoue).

Premier déploiement : ~10 à 15 min sur le Pi (téléchargement des images, démarrage séquentiel des 3 nœuds
Cassandra). Mises à jour : ~1 min.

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

URL publiques (Tailscale Funnel, HTTPS, sans port ouvert sur la box) :

```bash
# Sur le Pi, une fois (Funnel à autoriser sur le compte Tailscale au premier lancement)
LAN_IP=$(hostname -I | awk '{print $1}')
sudo tailscale funnel --bg http://$LAN_IP:80                      # dashboard + API
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:30300    # Grafana
tailscale funnel status
```

| Service | URL publique | Réseau local / Tailscale |
|---|---|---|
| Dashboard | `https://raspberrypi.<tailnet>.ts.net/` | `http://<ip-du-pi>/` |
| API (Swagger) | `https://raspberrypi.<tailnet>.ts.net/api/docs` | `http://<ip-du-pi>/api/docs` |
| Grafana | `https://raspberrypi.<tailnet>.ts.net:8443/` (identifiants : Secret `grafana-admin`) | `http://<ip-du-pi>:30300` |
| Prometheus | — (non publié) | `http://<ip-du-pi>:30090` |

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

Équivalent depuis la CI : relancer un run GitHub Actions antérieur (*Re-run all jobs*, qui redéploie son tag), ou exécuter
`scripts/rollback.sh --to-tag <tag>` avec le kubeconfig.

## Désinstallation

```bash
kubectl delete namespace mobility        # supprime aussi les PVC (données)
kubectl delete clusterrole,clusterrolebinding -l app.kubernetes.io/part-of=urban-mobility
```
