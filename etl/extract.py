"""EXTRACT: copia os dados das origens para data/raw (parquet), sem alterar nada.

Origens: banco Trader (somente leitura), B3 (Ibovespa oficial), Banco Central (CDI,
Selic meta, IPCA) e Yahoo (apenas conferência do Ibovespa).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

import pandas as pd

from config.settings import ANALYSIS_START, MIN_AVG_VOLUME, MIN_TRADING_DAYS, RAW_DIR
from database import queries as q
from database.connection import trader_engine
from etl.sources import b3_index, bcb, yahoo

log = logging.getLogger(__name__)
ETFS = ["BOVA11", "PIBB11", "SMAL11"]


def _save(df: pd.DataFrame, name: str) -> pd.DataFrame:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(RAW_DIR / f"{name}.parquet", index=False)
    log.info("raw/%s.parquet: %s linhas", name, len(df))
    return df


def extract_trader() -> dict[str, int]:
    eng = trader_engine()
    out = {}
    with eng.connect() as conn:
        p = {"inicio": ANALYSIS_START}
        out["trader_indice_mercado"] = len(_save(pd.read_sql(q.TRADER_INDICE_MERCADO, conn, params=p), "trader_indice_mercado"))
        out["trader_etfs"] = len(_save(pd.read_sql(q.TRADER_ETFS, conn, params={"tickers": ETFS}), "trader_etfs"))
        out["trader_ativos"] = len(_save(pd.read_sql(q.TRADER_ATIVOS, conn), "trader_ativos"))
        out["trader_volume_mercado"] = len(_save(pd.read_sql(q.TRADER_VOLUME_MERCADO, conn, params=p), "trader_volume_mercado"))
        params = {"inicio": ANALYSIS_START, "min_vol": MIN_AVG_VOLUME, "min_pregoes": MIN_TRADING_DAYS}
        out["trader_precos"] = len(_save(pd.read_sql(q.TRADER_PRECOS_UNIVERSO, conn, params=params), "trader_precos"))
    # notícias e agentes (schemas do Trader criados pela atualização diária); ausentes = tabela vazia
    for nome, consulta in (("trader_noticias", q.TRADER_NOTICIAS), ("trader_sinais", q.TRADER_SINAIS),
                           ("trader_patrimonio", q.TRADER_PATRIMONIO)):
        try:
            with eng.connect() as c2:
                df = pd.read_sql(consulta, c2)
        except Exception as exc:  # noqa: BLE001
            log.warning("%s indisponível (%s): gravando vazio", nome, type(exc).__name__)
            df = pd.DataFrame()
        out[nome] = len(_save(df, nome))
    return out


def extract_external() -> dict[str, int]:
    out = {}
    out["ibov_b3"] = len(_save(b3_index.fetch_ibovespa(ANALYSIS_START.year), "ibov_b3"))
    for codigo in (12, 432, 433):
        out[f"sgs_{codigo}"] = len(_save(bcb.fetch_sgs(codigo, ANALYSIS_START), f"sgs_{codigo}"))
    out["bvsp_yahoo"] = len(_save(yahoo.fetch_bvsp(), "bvsp_yahoo"))
    return out


def run(trader: bool = True, external: bool = True) -> dict[str, int]:
    counts: dict[str, int] = {}
    if trader:
        counts |= extract_trader()
    if external:
        counts |= extract_external()
    (RAW_DIR / "_extracao.json").write_text(
        json.dumps({"executado_em": datetime.now().isoformat(timespec="seconds"), "linhas": counts}, indent=2),
        encoding="utf-8",
    )
    return counts
