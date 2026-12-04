"""Les schémas versionnés dans database/ doivent rester identiques à ceux du code."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _generator():
    spec = importlib.util.spec_from_file_location(
        "generate_schemas", ROOT / "scripts/generate_schemas.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_postgres_reference_schema_is_up_to_date():
    expected = _generator().postgres_ddl()
    actual = (ROOT / "database/postgres/schema.sql").read_text(encoding="utf-8")
    assert actual == expected, "Lancer : python scripts/generate_schemas.py"


def test_cassandra_reference_schema_is_up_to_date():
    gen = _generator()
    actual = (ROOT / "database/cassandra/schema.cql").read_text(encoding="utf-8")
    assert actual == gen.cassandra_cql(), "Lancer : python scripts/generate_schemas.py"
    assert "'dc1': 3" in actual
