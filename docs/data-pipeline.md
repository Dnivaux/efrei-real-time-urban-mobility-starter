# Pipeline de données (ETL)

Code : [`data_pipeline/etl/`](../data_pipeline/etl) — lancement : `python -m etl` (boucle) ou `python -m etl --once`.

## Sources

| Source | Endpoint | Contenu utilisé | Criticité |
|---|---|---|---|
| Dott GBFS v2 (Paris) | `gbfs.json` → `free_bike_status` | identifiant, type, position, `current_fuel_percent`, `current_range_meters`, `is_disabled`, `is_reserved`, `last_reported` | **Bloquante** : run `failed` si indisponible |
| Dott GBFS v2 | `vehicle_types` | forme, propulsion, autonomie max, grilles tarifaires | Non bloquante |
| Dott GBFS v2 | `station_information` | places de stationnement : position, capacité (`vehicle_capacity`) | Non bloquante, rafraîchie toutes les `ETL_REFERENCE_REFRESH_MINUTES` (60) |
| Dott GBFS v2 | `geofencing_zones` | zones (MultiPolygon) et règles : vitesse max., `ride_allowed`, `ride_through_allowed`, `station_parking` | Idem |
| Dott GBFS v2 | `system_pricing_plans` | prix de déverrouillage, prix à la minute | Idem |
| Open-Meteo | `/v1/forecast?current=...` | température, précipitations, vent, code météo | Non bloquante : run `partial` |

Le flux GBFS multilingue est géré (premier langage disponible). Requêtes HTTP : session `requests` avec
`Retry` urllib3 (backoff exponentiel sur 429/5xx), timeout configurable ; toute erreur réseau ou JSON est
convertie en `SourceError` explicite.

## Nettoyage et transformation (Pandas)

`transform_vehicles()` — chaque règle est comptabilisée dans le **rapport qualité** du run :

| # | Règle | Traitement | Compteur |
|---|---|---|---|
| 1 | Identifiant `bike_id` absent ou vide | Ligne rejetée | `missing_id` |
| 2 | Coordonnées non numériques ou hors emprise Paris/petite couronne (lat 48,60–49,10 ; lon 1,90–2,80) | Ligne rejetée | `invalid_coordinates` |
| 3 | `last_reported` illisible ou > 1 h dans le futur | Horodatage invalidé (NULL) | `invalid_timestamp` |
| 4 | Doublons d'identifiant | Conservation du rapport le plus récent | `duplicates` |
| 5 | Batterie : fraction 0–1 (format GBFS) → ×100 ; déjà en % (1–100] conservée ; sinon NULL | Arrondi 0,1 % | `invalid_battery` |
| 6 | Autonomie : mètres → km ; valeurs négatives → NULL | Arrondi 0,01 km | `invalid_range` |
| 7 | Booléens hétérogènes (`true`, `1`, `"yes"`…) | Normalisés | — |
| 8 | Rapport plus ancien que 60 min | Marqué `is_stale` (non rejeté) | `stale` |

Colonnes dérivées (règles centralisées dans [`mobility_common/rules.py`](../mobility_common/rules.py), partagées ETL/API) :

| Colonne | Règle |
|---|---|
| `battery_level` | `critical` < 20 % ≤ `low` < 40 % ≤ `ok` ; `unknown` si batterie inconnue |
| `is_available` | **Estimation** : `not is_disabled and not is_reserved` (le GBFS n'expose pas l'état « en course ») |
| `status` | `disabled` prioritaire sur `reserved`, sinon `available` |

### Référentiels (stations, zones, tarifs)

Ces flux évoluent peu (≈ 6 Mo au total) : ils sont chargés au **premier run puis toutes les heures**, et une
panne n'interrompt jamais le snapshot véhicules (run `partial`).

| Référentiel | Règles |
|---|---|
| Stations | identifiant et coordonnées valides obligatoires (même emprise que les véhicules), doublons supprimés ; capacité = `capacity` sinon somme de `vehicle_capacity` ; capacité négative → nulle |
| Zones | seuls les `Polygon` / `MultiPolygon` non vides sont gardés ; règles fusionnées en gardant la plus contraignante ; identifiant = empreinte SHA-1 de la géométrie (le flux n'en fournit pas) ; géométrie en double → zone la plus restrictive |
| Catégorie de zone | traversée interdite → `no_ride` ; début/fin de trajet interdits → `station_only` ; sinon vitesse ≤ 10 km/h → `slow`, ≤ 16 → `reduced`, au-delà → `standard` (`mobility_common/rules.py`) |
| Tarifs | identifiant, prix ≥ 0 et devise ISO (3 lettres) obligatoires ; prix à la minute = premier segment valide ; types concernés déduits de `vehicle_types.pricing_plan_ids` |

> Le flux `station_status` de Dott Paris renvoie `num_bikes_available = 0` pour toutes les stations : il n'est
> donc pas utilisé. Le nombre de vélos proches d'une place est calculé côté dashboard (rayon de 30 m).
> Dott ne publie **pas de points de recharge** : les batteries sont échangées sur place par les équipes.

## Chargement

| Étape | Cible | Garanties |
|---|---|---|
| Journal | `ingestion_runs` | Créé au début (`running`), clôturé avec statut, compteurs et rapport qualité JSON |
| État courant | `vehicles_current` | Remplacement complet **dans une transaction** (aucun état partiel visible), insert par lots de 1 000 |
| Référentiel | `vehicle_types` | Upsert |
| Météo | `weather_observations` | Insert si nouvelle observation (clé = horodatage) |
| Agrégats | `fleet_stats_snapshots` | Une ligne par snapshot (totaux, niveaux, moyennes, météo) |
| Référentiels | `parking_stations`, `geofencing_zones`, `pricing_plans` | Remplacement atomique par table ; flux absent ou vide → données précédentes conservées |
| Historique | Cassandra `vehicle_history`, `fleet_stats_by_day` | Écritures concurrentes (64 en vol), cohérence **QUORUM**, TTL 3 jours, échecs partiels tolérés |

## Statuts d'un run

| Statut | Condition |
|---|---|
| `success` | Toutes les étapes réussies |
| `partial` | Données véhicules chargées dans PostgreSQL, mais météo et/ou Cassandra en échec |
| `failed` | Flux Dott indisponible ou écriture PostgreSQL impossible |

La boucle (`run_forever`) ne meurt jamais sur une exception ; `SIGTERM` (arrêt Kubernetes) termine proprement
le cycle en cours. Au démarrage, l'ETL **attend PostgreSQL** (30 tentatives × 5 s) et **se reconnecte à
Cassandra à chaque cycle** tant que le cluster n'est pas prêt.

## Métriques exposées (`:9100/metrics`)

| Métrique | Type | Description |
|---|---|---|
| `etl_runs_total{status}` | Counter | Runs par statut |
| `etl_run_duration_seconds` | Histogram | Durée des runs |
| `etl_last_success_timestamp_seconds` | Gauge | Dernier run réussi (alerte `EtlStalled`) |
| `etl_source_up{source}` | Gauge | Disponibilité de `dott` et `weather` |
| `etl_vehicles_ingested` / `etl_vehicles_rejected{reason}` | Gauge | Volumétrie et rejets du dernier run |
| `etl_fleet_vehicles{state}` / `etl_fleet_avg_battery_pct` | Gauge | État de la flotte |
| `etl_storage_write_errors_total{storage}` | Counter | Échecs d'écriture PostgreSQL / Cassandra |
| `etl_reference_items{kind}` | Gauge | Stations, zones et tarifs chargés |
| `etl_reference_last_refresh_timestamp_seconds` | Gauge | Dernier rafraîchissement des référentiels |
