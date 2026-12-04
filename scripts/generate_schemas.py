"""Génère les schémas de référence versionnés à partir du code (source unique de vérité).

    python scripts/generate_schemas.py

- database/postgres/schema.sql      : DDL PostgreSQL issu des tables SQLAlchemy
- database/cassandra/schema.cql     : keyspace RF=3 (datacenter dc1) + tables d'historique
Les tests (tests/test_reference_schemas.py) échouent si ces fichiers divergent du code.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from mobility_common.db.cassandra import schema_statements  # noqa: E402
from mobility_common.db.schema import metadata  # noqa: E402

CASSANDRA_KEYSPACE = "mobility"
CASSANDRA_DATACENTER = "dc1"
CASSANDRA_RF = 3


def postgres_ddl() -> str:
    dialect = postgresql.dialect()
    parts = [
        "-- Schéma PostgreSQL de référence — GÉNÉRÉ par scripts/generate_schemas.py.",
        "-- Appliqué automatiquement par l'ETL et l'API au démarrage (metadata.create_all).",
        "",
    ]
    for table in metadata.sorted_tables:
        parts.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        for index in sorted(table.indexes, key=lambda i: i.name or ""):
            parts.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
        parts.append("")
    # SQLAlchemy indente avec des tabulations et laisse des espaces en fin de ligne
    lines = ("\n".join(parts)).splitlines()
    return "\n".join(line.rstrip().replace("\t", "    ") for line in lines) + "\n"


def cassandra_cql() -> str:
    header = [
        "-- Schéma Cassandra de référence — GÉNÉRÉ par scripts/generate_schemas.py.",
        f"-- Keyspace {CASSANDRA_KEYSPACE} : NetworkTopologyStrategy, "
        f"RF={CASSANDRA_RF} sur le datacenter {CASSANDRA_DATACENTER}.",
        "-- Appliqué par le Job Kubernetes cassandra-schema (k8s/base/cassandra/schema-job.yaml).",
        "",
        "",
    ]
    body = [
        stmt + ";"
        for stmt in schema_statements(CASSANDRA_KEYSPACE, CASSANDRA_DATACENTER, CASSANDRA_RF)
    ]
    return "\n".join(header) + "\n\n".join(body) + "\n"


def main() -> None:
    (ROOT / "database/postgres/schema.sql").write_text(postgres_ddl(), encoding="utf-8")
    (ROOT / "database/cassandra/schema.cql").write_text(cassandra_cql(), encoding="utf-8")
    print("Schémas régénérés dans database/")


if __name__ == "__main__":
    main()
