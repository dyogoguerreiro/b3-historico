"""Conexões com os bancos.

- Trader: engine em modo SOMENTE LEITURA (default_transaction_read_only=on). Qualquer
  tentativa de escrita falha no próprio PostgreSQL — protege o banco original.
- Supabase: engine "admin" (só ETL local) e engine "reader" (app, papel com SELECT).
"""
from __future__ import annotations

import logging
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from config.settings import get_settings

log = logging.getLogger(__name__)


class ConfigError(RuntimeError):
    """Variável de ambiente obrigatória ausente."""


def _require(value: str | None, name: str) -> str:
    if not value:
        raise ConfigError(f"Variável {name} não configurada (veja .env.example).")
    return _normalize(value)


def _normalize(url: str) -> str:
    """Aceita a URI copiada do painel (postgres:// ou postgresql://) e fixa o driver psycopg2."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


@lru_cache(maxsize=1)
def trader_engine() -> Engine:
    url = _require(get_settings().trader_db_url, "TRADER_DB_URL")
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=600000"},
    )


@lru_cache(maxsize=1)
def supabase_admin_engine() -> Engine:
    url = _require(get_settings().supabase_admin_url, "SUPABASE_ADMIN_DB_URL")
    return create_engine(url, pool_pre_ping=True, connect_args={"sslmode": "require"})


@lru_cache(maxsize=1)
def supabase_reader_engine() -> Engine:
    url = _require(get_settings().supabase_reader_url, "SUPABASE_READER_DB_URL")
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        connect_args={
            "sslmode": "require",
            "options": "-c default_transaction_read_only=on -c statement_timeout=30000",
        },
    )


def ping(engine: Engine) -> bool:
    """Testa a conexão sem expor detalhes (mensagens de erro podem conter host/usuário)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Falha de conexão: %s", type(exc).__name__)
        return False
