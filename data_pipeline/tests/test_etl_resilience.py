"""Résilience au démarrage : dépendances pas encore prêtes (cas courant sous Kubernetes)."""

import pytest
from etl.load_cassandra import ReconnectingCassandraLoader
from etl.scheduler import wait_for


class _Loader:
    def __init__(self):
        self.calls = []

    def load_snapshot(self, **kwargs):
        self.calls.append(kwargs)
        return 42


def test_reconnecting_loader_retries_until_cassandra_is_up():
    attempts = {"n": 0}
    inner = _Loader()

    def connect():
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ConnectionError("NoHostAvailable")
        return inner

    loader = ReconnectingCassandraLoader(connect)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            loader.load_snapshot(run_id="r")
        assert not loader.connected

    assert loader.load_snapshot(run_id="r3") == 42
    assert loader.connected
    # Une fois connecté, on ne se reconnecte plus à chaque cycle
    assert loader.load_snapshot(run_id="r4") == 42
    assert attempts["n"] == 3
    assert [c["run_id"] for c in inner.calls] == ["r3", "r4"]


def test_wait_for_retries_then_returns():
    sleeps = []
    state = {"n": 0}

    def action():
        state["n"] += 1
        if state["n"] < 3:
            raise OSError("connection refused")
        return "ready"

    assert (
        wait_for(action, "PostgreSQL", attempts=5, delay_seconds=2, sleep=sleeps.append) == "ready"
    )
    assert sleeps == [2, 2]


def test_wait_for_gives_up_after_max_attempts():
    sleeps = []

    def action():
        raise OSError("connection refused")

    with pytest.raises(OSError):
        wait_for(action, "PostgreSQL", attempts=3, delay_seconds=1, sleep=sleeps.append)
    assert sleeps == [1, 1]


def test_wait_for_rejects_zero_attempts():
    with pytest.raises(RuntimeError):
        wait_for(lambda: None, "x", attempts=0)
