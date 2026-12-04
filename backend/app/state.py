"""Ressources partagées de l'application (moteur SQL, session Cassandra)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

# Retourne (cluster, session) ou lève une exception si Cassandra est injoignable.
CassandraConnector = Callable[[], tuple[Any, Any]]


@dataclass
class AppResources:
    engine: Engine
    cassandra_session: Any | None = None
    cassandra_cluster: Any | None = None
    cassandra_read_cl: int | None = None
    cassandra_keyspace: str = "mobility"
    # Reconnexion paresseuse : sous Kubernetes, l'API démarre souvent avant que les
    # nœuds Cassandra soient prêts. On retente au plus toutes les `reconnect_interval`.
    cassandra_connector: CassandraConnector | None = None
    reconnect_interval_seconds: float = 30.0
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _last_attempt: float | None = field(default=None, repr=False)

    @property
    def cassandra_expected(self) -> bool:
        """Cassandra fait-il partie de la configuration (connecté ou à reconnecter) ?"""
        return self.cassandra_session is not None or self.cassandra_connector is not None

    def ensure_cassandra(self) -> bool:
        """Établit la session si nécessaire ; retourne True si une session est disponible."""
        if self.cassandra_session is not None:
            return True
        if self.cassandra_connector is None:
            return False
        with self._lock:
            if self.cassandra_session is not None:
                return True
            now = self.clock()
            if (
                self._last_attempt is not None
                and now - self._last_attempt < self.reconnect_interval_seconds
            ):
                return False
            self._last_attempt = now
            try:
                cluster, session = self.cassandra_connector()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Cassandra toujours indisponible : %s", exc)
                return False
            self.cassandra_cluster, self.cassandra_session = cluster, session
            logger.info("Connexion à Cassandra établie")
            return True

    def history_repository(self) -> Any:
        from app.repositories.history import HistoryRepository

        self.ensure_cassandra()
        return HistoryRepository(
            self.engine, self.cassandra_session, self.cassandra_read_cl, self.cassandra_keyspace
        )

    def cassandra_hosts(self) -> list[tuple[str, bool]]:
        """Retourne [(adresse, is_up)] pour chaque nœud connu du driver."""
        if self.cassandra_cluster is None:
            return []
        try:
            return [
                (str(h.endpoint.address), bool(h.is_up))
                for h in self.cassandra_cluster.metadata.all_hosts()
            ]
        except Exception:  # noqa: BLE001
            return []
