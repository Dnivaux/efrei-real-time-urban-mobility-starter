"""Client HTTP robuste : retries exponentiels, timeouts, validation JSON."""

from __future__ import annotations

from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "EFREI-Urban-Mobility-Intelligence/1.0 (+educational project)"


class SourceError(RuntimeError):
    """Erreur de récupération ou d'interprétation d'une source externe."""


def build_session(max_retries: int = 3, backoff: float = 1.0) -> requests.Session:
    retry = Retry(
        total=max_retries,
        connect=max_retries,
        read=max_retries,
        status=max_retries,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return session


def get_json(
    session: requests.Session,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float = 20,
) -> dict[str, Any]:
    try:
        response = session.get(url, params=params, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise SourceError(f"Échec de la requête {url} : {exc}") from exc
    except ValueError as exc:
        raise SourceError(f"Réponse non JSON pour {url}") from exc
    if not isinstance(payload, dict):
        raise SourceError(f"Format JSON inattendu pour {url} (objet attendu)")
    return payload
