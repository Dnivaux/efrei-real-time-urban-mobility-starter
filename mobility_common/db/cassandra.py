"""Connexion Cassandra et schéma de l'historique.

Modèle orienté requêtes :
- vehicle_history     : PRIMARY KEY ((vehicle_id), ingested_at)  -> historique d'un véhicule
- fleet_stats_by_day  : PRIMARY KEY ((day), ingested_at)         -> évolution de la flotte
- consistency_probe   : table dédiée aux tests ONE / QUORUM / ALL
"""

from __future__ import annotations

import logging
import re
from typing import Any

from mobility_common.settings import CassandraSettings

logger = logging.getLogger(__name__)

_IDENTIFIER = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,47}$")


def _safe_identifier(value: str) -> str:
    if not _IDENTIFIER.match(value):
        raise ValueError(f"Identifiant Cassandra invalide : {value!r}")
    return value


def schema_statements(keyspace: str, datacenter: str, replication_factor: int) -> list[str]:
    ks = _safe_identifier(keyspace)
    dc = _safe_identifier(datacenter)
    rf = int(replication_factor)
    return [
        (
            f"CREATE KEYSPACE IF NOT EXISTS {ks} WITH replication = "
            f"{{'class': 'NetworkTopologyStrategy', '{dc}': {rf}}} AND durable_writes = true"
        ),
        (
            f"CREATE TABLE IF NOT EXISTS {ks}.vehicle_history ("
            "vehicle_id text, ingested_at timestamp, lat double, lon double, "
            "battery_pct double, range_km double, is_disabled boolean, is_reserved boolean, "
            "is_available boolean, battery_level text, status text, run_id text, "
            "PRIMARY KEY ((vehicle_id), ingested_at)"
            ") WITH CLUSTERING ORDER BY (ingested_at DESC) "
            "AND compaction = {'class': 'TimeWindowCompactionStrategy', "
            "'compaction_window_unit': 'HOURS', 'compaction_window_size': 6}"
        ),
        (
            f"CREATE TABLE IF NOT EXISTS {ks}.fleet_stats_by_day ("
            "day text, ingested_at timestamp, run_id text, total int, available int, "
            "disabled int, reserved int, critical int, low int, ok int, "
            "avg_battery_pct double, avg_range_km double, temperature_c double, "
            "precipitation_mm double, PRIMARY KEY ((day), ingested_at)"
            ") WITH CLUSTERING ORDER BY (ingested_at DESC)"
        ),
        (
            f"CREATE TABLE IF NOT EXISTS {ks}.consistency_probe ("
            "scenario text, key text, value text, written_at timestamp, "
            "PRIMARY KEY ((scenario), key)) "
            # Table de test : pas de lecture spéculative, pour observer le comportement brut
            # des niveaux de cohérence (le coordinateur n'interroge que les répliques requises).
            "WITH speculative_retry = 'NONE'"
        ),
    ]


def connect(settings: CassandraSettings) -> tuple[Any, Any]:  # pragma: no cover - réseau réel
    """Ouvre une connexion au cluster ; retourne (cluster, session)."""
    from cassandra.auth import PlainTextAuthProvider
    from cassandra.cluster import EXEC_PROFILE_DEFAULT, Cluster, ExecutionProfile
    from cassandra.policies import DCAwareRoundRobinPolicy, TokenAwarePolicy

    auth = None
    if settings.username and settings.password:
        auth = PlainTextAuthProvider(settings.username, settings.password.get_secret_value())
    profile = ExecutionProfile(
        load_balancing_policy=TokenAwarePolicy(
            DCAwareRoundRobinPolicy(local_dc=settings.datacenter)
        ),
        request_timeout=15,
    )
    cluster = Cluster(
        contact_points=settings.hosts,
        port=settings.port,
        auth_provider=auth,
        execution_profiles={EXEC_PROFILE_DEFAULT: profile},
        protocol_version=5,
        connect_timeout=settings.connect_timeout_seconds,
    )
    session = cluster.connect()
    logger.info("Connecté à Cassandra (%s)", ", ".join(settings.hosts))
    return cluster, session


def ensure_schema(session: Any, settings: CassandraSettings) -> None:
    for statement in schema_statements(
        settings.keyspace, settings.datacenter, settings.replication_factor
    ):
        session.execute(statement)
    # Pas de `USE keyspace` : les requêtes utilisent des noms qualifiés (bonne pratique driver).


def consistency_level(name: str) -> int:
    """Convertit un nom (ONE, QUORUM, ALL, LOCAL_QUORUM...) en constante du driver."""
    from cassandra import ConsistencyLevel

    value = ConsistencyLevel.name_to_value.get(name.upper())
    if value is None:
        raise ValueError(f"Niveau de cohérence inconnu : {name}")
    return value
