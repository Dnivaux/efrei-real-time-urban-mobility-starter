# API REST

FastAPI — documentation interactive : **`/api/docs`** (Swagger) et `/api/openapi.json`.
L'API est en **lecture seule** (GET) ; les écritures sont faites par l'ETL.

## Endpoints

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/health` | Liveness : le processus répond (version, uptime) |
| GET | `/api/health/ready` | Readiness : PostgreSQL requis (503 sinon), Cassandra optionnel (`degraded`) |
| GET | `/api/vehicles` | Liste paginée et filtrée (`limit` ≤ 5000, `offset`, `sort` = `battery_asc`, `battery_desc`, `range_asc`, `range_desc`, `recent`) |
| GET | `/api/vehicles/geojson` | FeatureCollection filtrée pour la carte |
| GET | `/api/vehicles/{id}` | Détail d'un véhicule |
| GET | `/api/vehicles/{id}/history?hours=24` | Historique d'un véhicule (Cassandra) |
| GET | `/api/vehicle-types` | Référentiel des types |
| GET | `/api/stations?bbox=` | Places de stationnement Dott (GeoJSON : identifiant, nom, capacité), filtrables par emprise |
| GET | `/api/zones?category=` | Zones réglementées (GeoJSON) : `no_ride`, `station_only`, `slow`, `reduced`, `standard` ; vitesse max., traversée / début-fin de trajet autorisés |
| GET | `/api/zones/summary` | Nombre de zones par catégorie |
| GET | `/api/pricing` | Grilles tarifaires (déverrouillage, prix à la minute, types concernés) |
| GET | `/api/kpis` | Indicateurs clés (filtrés) |
| GET | `/api/stats/battery-distribution` | Histogramme batterie (tranches de 10 %) |
| GET | `/api/stats/range-distribution` | Histogramme autonomie (tranches de 10 km) |
| GET | `/api/stats/status` | Répartition disponible / réservé / désactivé |
| GET | `/api/stats/battery-levels` | Répartition critique / faible / correct / inconnu |
| GET | `/api/history/fleet?hours=24` ou `?start=&end=` | Évolution de la flotte (max 31 jours) ; champ `source` = `cassandra` ou `postgres` |
| GET | `/api/meta` | Règles métier (seuils, règle de disponibilité), sources, intervalle ETL |
| GET | `/api/ingestion/latest` · `/api/ingestion/runs` | Dernier run / journal d'ingestion |
| GET | `/api/weather/current` · `/api/weather/history` | Météo |
| GET | `/metrics` | Métriques Prometheus |

## Filtres communs

Acceptés par `/vehicles`, `/vehicles/geojson`, `/kpis` et `/stats/*` :

| Paramètre | Exemple | Effet |
|---|---|---|
| `battery_min` / `battery_max` | `battery_max=20` | Batterie ≥ min et **< max** (borne haute exclusive : `battery_max=20` = critiques) |
| `range_min` / `range_max` | `range_min=5` | Autonomie en km |
| `available` | `true` | Disponibilité estimée |
| `status` | `status=available,reserved` | Liste de statuts |
| `level` | `level=critical` | Niveau de batterie |
| `vehicle_type` | `vehicle_type=dott_scooter` | Type(s) de véhicule |
| `bbox` | `2.25,48.81,2.42,48.90` | Emprise `lon_min,lat_min,lon_max,lat_max` |
| `q` | `q=01d2` | Préfixe d'identifiant (≥ 2 caractères, échappé) |
| `include_stale` | `false` | Exclure les remontées de plus d'une heure |

Exemple — véhicules disponibles à recharger en priorité :

```bash
curl "http://localhost:8000/api/vehicles?battery_max=20&available=true&sort=battery_asc&limit=50"
```

## Santé et codes de retour

| Situation | `/api/health` | `/api/health/ready` |
|---|---|---|
| Tout fonctionne | 200 `ok` | 200 `ok` + `checks` |
| Cassandra injoignable | 200 | 200 `degraded` (`cassandra: down`) — historique servi par PostgreSQL |
| PostgreSQL injoignable | 200 | **503** `down` → pod retiré du Service Kubernetes |

Erreurs : validation 422 (Pydantic), véhicule inconnu 404, erreur interne 500 en JSON sans fuite de trace.
