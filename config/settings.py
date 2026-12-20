"""Configurações centrais do projeto.

Credenciais NUNCA ficam no código: são lidas de variáveis de ambiente (.env local)
ou de st.secrets (Streamlit Cloud). Ver .env.example.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False)
# Segredos ficam fora do servidor, no computador do banco (não vão para o Z: nem para o GitHub)
load_dotenv(Path(os.getenv("TRADER_SEGREDOS", "C:/TRADER/segredos")) / ".env", override=False)

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
EXPORTS_DIR = DATA_DIR / "exports"
ASSETS_DIR = ROOT / "assets"
DOCS_DIR = ROOT / "docs"

# Início da análise: Plano Real (moedas anteriores não são comparáveis)
ANALYSIS_START = date(1994, 7, 4)
TRADING_DAYS = 252

# Universo de ativos analisados
MIN_AVG_VOLUME = 1_000_000.0  # R$ por dia (média de 21 pregões, máximo histórico)
MIN_TRADING_DAYS = 252
MAX_ASSETS_DAILY = 300  # ativos com série diária no Supabase (limite do plano gratuito)

SCHEMA = "b3hist"


def _secret(name: str) -> str | None:
    """Lê primeiro do ambiente; se não houver, tenta st.secrets (Streamlit Cloud)."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st  # import tardio: o ETL roda sem Streamlit

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:  # sem secrets.toml ou fora do Streamlit
        return None
    return None


@dataclass(frozen=True)
class Settings:
    # Banco do Trader (local, SOMENTE LEITURA). Sem senha na URL: use pgpass.conf ou TRADER_DB_PASSWORD.
    trader_db_url: str | None
    # Supabase: URL do dono (só ETL local) e URL do papel leitor (app)
    supabase_admin_url: str | None
    supabase_reader_url: str | None
    app_env: str  # "dev" ou "prod"

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


def get_settings() -> Settings:
    return Settings(
        trader_db_url=_secret("TRADER_DB_URL"),
        supabase_admin_url=_secret("SUPABASE_ADMIN_DB_URL"),
        supabase_reader_url=_secret("SUPABASE_READER_DB_URL"),
        app_env=(_secret("APP_ENV") or "dev").lower(),
    )
