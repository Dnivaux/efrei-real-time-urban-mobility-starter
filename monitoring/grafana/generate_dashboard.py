"""Génère le tableau de bord Grafana de supervision technique (JSON versionné).

Usage : python monitoring/grafana/generate_dashboard.py
Le JSON produit est provisionné automatiquement par Grafana (docker compose et Kubernetes).
"""

from __future__ import annotations

import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
OUTPUT = Path(__file__).parent / "dashboards" / "mobility-technical.json"

_next_id = iter(range(1, 1000))


def target(expr: str, legend: str = "") -> dict:
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": "A"}


def stat(title, expr, x, y, w=4, h=4, unit="none", thresholds=None, mappings=None, legend=""):
    return {
        "id": next(_next_id),
        "type": "stat",
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(expr, legend)],
        "options": {
            "colorMode": "background",
            "graphMode": "none",
            "reduceOptions": {"calcs": ["lastNotNull"]},
        },
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "mappings": mappings or [],
                "thresholds": {
                    "mode": "absolute",
                    "steps": thresholds
                    or [{"color": "red", "value": None}, {"color": "green", "value": 1}],
                },
            },
            "overrides": [],
        },
    }


def timeseries(title, targets, x, y, w=12, h=8, unit="none", stack=False):
    return {
        "id": next(_next_id),
        "type": "timeseries",
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [dict(target(e, leg), refId=chr(65 + i)) for i, (e, leg) in enumerate(targets)],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "custom": {
                    "lineWidth": 2,
                    "fillOpacity": 12,
                    "showPoints": "never",
                    "stacking": {"mode": "normal" if stack else "none"},
                },
            },
            "overrides": [],
        },
        "options": {
            "legend": {"displayMode": "list", "placement": "bottom"},
            "tooltip": {"mode": "multi"},
        },
    }


def row(title, y):
    return {
        "id": next(_next_id),
        "type": "row",
        "title": title,
        "collapsed": False,
        "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
        "panels": [],
    }


UPDOWN = [{"type": "value", "options": {"0": {"text": "DOWN"}, "1": {"text": "UP"}}}]

panels = [
    row("Disponibilité des services", 0),
    stat("API", 'max(up{job=~".*mobility-api.*"})', 0, 1, mappings=UPDOWN),
    stat("ETL", 'max(up{job=~".*mobility-etl.*"})', 4, 1, mappings=UPDOWN),
    stat(
        "PostgreSQL (vu par l'API)",
        'max(mobility_dependency_up{name="postgres"})',
        8,
        1,
        mappings=UPDOWN,
    ),
    stat(
        "Nœuds Cassandra up",
        "sum(mobility_cassandra_node_up)",
        12,
        1,
        thresholds=[
            {"color": "red", "value": None},
            {"color": "orange", "value": 2},
            {"color": "green", "value": 3},
        ],
    ),
    stat(
        "Âge du dernier snapshot",
        "time() - max(etl_last_success_timestamp_seconds)",
        16,
        1,
        unit="s",
        thresholds=[
            {"color": "green", "value": None},
            {"color": "orange", "value": 600},
            {"color": "red", "value": 900},
        ],
    ),
    stat(
        "Pods non prêts (namespace mobility)",
        'sum(kube_pod_status_ready{namespace="mobility",condition="false"}) or vector(0)',
        20,
        1,
        thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
    ),
    row("API FastAPI", 5),
    timeseries(
        "Requêtes / s par route",
        [("sum by (handler) (rate(http_requests_total[5m]))", "{{handler}}")],
        0,
        6,
        w=8,
        unit="reqps",
    ),
    timeseries(
        "Latence p95 par route",
        [
            (
                "histogram_quantile(0.95, sum by (le, handler) (rate(http_request_duration_seconds_bucket[5m])))",
                "{{handler}}",
            )
        ],
        8,
        6,
        w=8,
        unit="s",
    ),
    timeseries(
        "Taux d'erreurs 5xx",
        [
            (
                'sum(rate(http_requests_total{status=~"5.."}[5m])) / clamp_min(sum(rate(http_requests_total[5m])), 1e-9)',
                "5xx",
            )
        ],
        16,
        6,
        w=8,
        unit="percentunit",
    ),
    row("Pipeline ETL", 14),
    timeseries(
        "Exécutions par statut (1 h)",
        [("sum by (status) (increase(etl_runs_total[1h]))", "{{status}}")],
        0,
        15,
        w=8,
    ),
    timeseries(
        "Durée d'exécution p95",
        [
            (
                "histogram_quantile(0.95, sum by (le) (rate(etl_run_duration_seconds_bucket[30m])))",
                "p95",
            )
        ],
        8,
        15,
        w=8,
        unit="s",
    ),
    timeseries(
        "Sources externes (1 = OK)",
        [("etl_source_up", "{{source}}")],
        16,
        15,
        w=8,
    ),
    timeseries(
        "Flotte : véhicules ingérés / critiques / disponibles",
        [
            ("etl_vehicles_ingested", "ingérés"),
            ('etl_fleet_vehicles{state="available"}', "disponibles"),
            ('etl_fleet_vehicles{state="critical"}', "critiques"),
        ],
        0,
        23,
        w=12,
    ),
    timeseries(
        "Enregistrements rejetés par motif", [("etl_vehicles_rejected", "{{reason}}")], 12, 23, w=12
    ),
    row("Cassandra", 31),
    timeseries(
        "État des nœuds (driver)", [("mobility_cassandra_node_up", "{{address}}")], 0, 32, w=12
    ),
    timeseries(
        "Pods Cassandra prêts",
        [
            (
                'kube_pod_status_ready{namespace="mobility",pod=~"cassandra-.*",condition="true"}',
                "{{pod}}",
            )
        ],
        12,
        32,
        w=12,
    ),
    row("Kubernetes — ressources", 40),
    timeseries(
        "CPU par pod",
        [
            (
                'sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="mobility",container!=""}[5m]))',
                "{{pod}}",
            )
        ],
        0,
        41,
        w=8,
        unit="cores",
    ),
    timeseries(
        "Mémoire par pod",
        [
            (
                'sum by (pod) (container_memory_working_set_bytes{namespace="mobility",container!=""})',
                "{{pod}}",
            )
        ],
        8,
        41,
        w=8,
        unit="bytes",
    ),
    timeseries(
        "Redémarrages de conteneurs (1 h)",
        [
            (
                'sum by (pod) (increase(kube_pod_container_status_restarts_total{namespace="mobility"}[1h]))',
                "{{pod}}",
            )
        ],
        16,
        41,
        w=8,
    ),
    timeseries(
        "Nœud : CPU / mémoire utilisés",
        [
            ('1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))', "CPU"),
            ("1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes", "Mémoire"),
        ],
        0,
        49,
        w=12,
        unit="percentunit",
    ),
    timeseries(
        "Volumes persistants : espace utilisé",
        [
            (
                "kubelet_volume_stats_used_bytes / kubelet_volume_stats_capacity_bytes",
                "{{persistentvolumeclaim}}",
            )
        ],
        12,
        49,
        w=12,
        unit="percentunit",
    ),
]

dashboard = {
    "uid": "mobility-technical",
    "title": "Urban Mobility — Supervision technique",
    "description": "Disponibilité, performances et ressources (distinct du dashboard métier React).",
    "tags": ["mobility", "efrei", "cicd"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "30s",
    "time": {"from": "now-6h", "to": "now"},
    "editable": False,
    "panels": panels,
    "templating": {"list": []},
    "annotations": {"list": []},
}

if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Dashboard écrit dans {OUTPUT}")
