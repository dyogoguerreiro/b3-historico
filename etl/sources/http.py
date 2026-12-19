"""Cliente HTTP com timeout, retentativas e validação básica."""
from __future__ import annotations

import logging
import time

import requests

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "Mozilla/5.0 (projeto academico de analise de dados)", "Accept": "application/json"}


def get_json(url: str, params: dict | None = None, retries: int = 4, timeout: int = 40):
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            last = exc
            wait = 2 ** attempt
            log.warning("Tentativa %s/%s falhou (%s); nova tentativa em %ss", attempt, retries, type(exc).__name__, wait)
            time.sleep(wait)
    raise RuntimeError(f"Falha ao acessar {url.split('?')[0]}") from last
