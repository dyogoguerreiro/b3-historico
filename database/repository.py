"""Acesso a dados para o app.

Produção (Streamlit Cloud): lê do Supabase com o papel leitor_app (somente SELECT).
Desenvolvimento: se o Supabase não estiver configurado, lê data/processed/*.parquet.
Erros de conexão são registrados sem expor host/usuário/senha.
"""
from __future__ import annotations

import json
import logging
from datetime import date

import pandas as pd
from sqlalchemy import text

from config.settings import PROCESSED_DIR, get_settings
from database import queries as q

log = logging.getLogger(__name__)

PARQUET = {
    "dim_ativo": "ativos",
    "dim_evento": "eventos",
    "fato_indice_diario": "indice_diario",
    "fato_preco_diario": "precos_diario",
    "fato_retorno_mensal": "retorno_mensal",
    "fato_amplitude": "amplitude",
    "fato_mercado_diario": "mercado_diario",
    "fato_macro_diario": "macro_diario",
    "fato_macro_mensal": "macro_mensal",
    "fato_noticia": "noticias",
    "fato_sinal": "sinais",
    "fato_patrimonio_agentes": "patrimonio_agentes",
}
DATE_COLS = ("data", "mes", "inicio", "fim", "primeira_data", "ultima_data", "executado_em", "publicado")


class DataUnavailable(RuntimeError):
    pass


def source() -> str:
    s = get_settings()
    if s.supabase_reader_url:
        return "supabase"
    if not s.is_prod and (PROCESSED_DIR / "indice_diario.parquet").exists():
        return "local"
    raise DataUnavailable("Fonte de dados não configurada.")


def _engine():
    from database.connection import supabase_reader_engine

    return supabase_reader_engine()


def _fix_dates(df: pd.DataFrame) -> pd.DataFrame:
    for c in DATE_COLS:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=(c in ("executado_em", "publicado")))
            if c in ("executado_em", "publicado"):
                df[c] = df[c].dt.tz_convert("America/Sao_Paulo").dt.tz_localize(None)
    return df


def load_table(name: str) -> pd.DataFrame:
    if name not in q.ALLOWED_TABLES:
        raise ValueError(f"Tabela não permitida: {name!r}")
    try:
        if source() == "supabase":
            with _engine().connect() as conn:
                df = pd.read_sql(text(q.select_all(name)), conn)
        else:
            if name == "meta_carga":
                return pd.DataFrame()
            p = PROCESSED_DIR / f"{PARQUET[name]}.parquet"
            if not p.exists():
                return pd.DataFrame()
            df = pd.read_parquet(p)
    except DataUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        log.error("Falha ao ler %s (%s)", name, type(exc).__name__)
        raise DataUnavailable(f"Não foi possível ler {name}.") from None
    return _fix_dates(df)


def load_asset_prices(tickers: list[str], start: date, end: date) -> pd.DataFrame:
    tickers = [t for t in tickers if isinstance(t, str) and t.isalnum() and len(t) <= 12][:30]  # validação de entrada
    if not tickers:
        return pd.DataFrame(columns=["ticker", "data", "fechamento", "volume"])
    if source() == "supabase":
        with _engine().connect() as conn:
            df = pd.read_sql(q.APP_PRECOS_ATIVOS, conn, params={"tickers": tickers, "inicio": start, "fim": end})
    else:
        df = pd.read_parquet(PROCESSED_DIR / "precos_diario.parquet", columns=["ticker", "data", "fechamento", "volume"],
                             filters=[("ticker", "in", tickers)])
        df = df[(df["data"] >= pd.Timestamp(start)) & (df["data"] <= pd.Timestamp(end))]
    return _fix_dates(df)


def quality_report() -> dict:
    """Relatório de validação do último ETL (gerado localmente; incluído no repositório)."""
    p = PROCESSED_DIR / "_validacao.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
