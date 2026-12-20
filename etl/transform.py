"""TRANSFORM: limpa, ajusta e organiza os dados brutos em tabelas analíticas (data/processed).

Decisões documentadas (ver docs/02_planejamento.md e docs/qualidade_dados.md):
1. Ibovespa B3: antes de 03/03/1997 a série está em outra escala (divisão por 10 na data);
   valores anteriores são divididos por 10 para manter a continuidade dos retornos.
2. Saltos suspeitos em ativos: retorno diário > +200% ou < -80%, ou |r| > 50% com reversão
   > 30% no pregão seguinte, ou retorno após lacuna > 30 dias corridos. O retorno desses
   dias vira ausente (não entra em estatísticas) e a série é encadeada pelos retornos válidos.
   Nenhum valor é inventado: apenas excluído e registrado em saltos_suspeitos.parquet.
3. Nenhuma lacuna é preenchida com dado fictício.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from config.settings import ANALYSIS_START, MAX_ASSETS_DAILY, MIN_AVG_VOLUME, MIN_TRADING_DAYS, PROCESSED_DIR, RAW_DIR

log = logging.getLogger(__name__)
IBOV_SCALE_BREAK = pd.Timestamp("1997-03-03")
START = pd.Timestamp(ANALYSIS_START)


def _raw(name: str) -> pd.DataFrame:
    return pd.read_parquet(RAW_DIR / f"{name}.parquet")


def _to_dt(df: pd.DataFrame, col: str = "data") -> pd.DataFrame:
    df[col] = pd.to_datetime(df[col])
    return df


def _num(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return df


# ------------------------------------------------------------------ séries de índice
def ibovespa(raw: pd.DataFrame) -> pd.DataFrame:
    df = _to_dt(raw.copy())
    df = _num(df, ["fechamento"])
    df.loc[df["data"] < IBOV_SCALE_BREAK, "fechamento"] /= 10.0
    df = df[df["data"] >= START].sort_values("data").drop_duplicates("data")
    df["retorno"] = df["fechamento"].pct_change()
    df["serie"] = "IBOV"
    return df[["serie", "data", "fechamento", "retorno", "fonte"]]


def etfs(raw: pd.DataFrame) -> pd.DataFrame:
    df = _num(_to_dt(raw.copy()), ["fechamento", "volume"]).sort_values(["ticker", "data"])
    df["retorno"] = df.groupby("ticker")["fechamento"].pct_change()
    df["fonte"] = "Trader - b3.cotacao (COTAHIST, codbdi 2 e 14)"
    return df.rename(columns={"ticker": "serie"})[["serie", "data", "fechamento", "retorno", "fonte"]]


def equal_weight(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = _to_dt(raw.copy()).sort_values("data")
    df = _num(df, ["retorno", "acoes", "sobem", "caem", "pct_acima_mm200", "novas_maximas", "novas_minimas"])
    idx = pd.DataFrame(
        {
            "serie": "EQW",
            "data": df["data"],
            "fechamento": 100.0 * (1.0 + df["retorno"].fillna(0.0)).cumprod(),
            "retorno": df["retorno"],
            "fonte": "Trader - analise.indice_mercado (igual-ponderado, base 100 em 05/07/1994)",
        }
    )
    amp = df.drop(columns=["retorno"]).copy()
    return idx, amp


# ------------------------------------------------------------------ macro
def macro(cdi: pd.DataFrame, selic: pd.DataFrame, ipca: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    cdi = _to_dt(cdi.copy())
    selic = _to_dt(selic.copy())
    ipca = _to_dt(ipca.copy())
    d = cdi[["data", "valor"]].rename(columns={"valor": "cdi_dia_pct"})
    d = d.merge(selic[["data", "valor"]].rename(columns={"valor": "selic_meta_aa"}), on="data", how="left")
    d = d.sort_values("data")
    d["selic_meta_aa"] = d["selic_meta_aa"].ffill()  # meta vale até a próxima decisão do Copom (não é dado inventado)
    d["cdi_dia"] = d["cdi_dia_pct"] / 100.0
    d["cdi_aa"] = (1 + d["cdi_dia"]) ** 252 - 1

    m = ipca[["data", "valor"]].rename(columns={"data": "mes", "valor": "ipca_mes_pct"}).sort_values("mes")
    m["ipca_mes"] = m["ipca_mes_pct"] / 100.0
    m["ipca_12m"] = (1 + m["ipca_mes"]).rolling(12).apply(np.prod, raw=True) - 1
    cdi_m = d.set_index("data")["cdi_dia"].add(1).resample("MS").prod().sub(1).rename("cdi_mes").reset_index()
    cdi_m = cdi_m.rename(columns={"data": "mes"})
    m = m.merge(cdi_m, on="mes", how="outer").sort_values("mes")
    m["cdi_12m"] = (1 + m["cdi_mes"]).rolling(12).apply(np.prod, raw=True) - 1
    return d[["data", "cdi_dia", "cdi_aa", "selic_meta_aa"]], m[["mes", "ipca_mes", "ipca_12m", "cdi_mes", "cdi_12m"]]


# ------------------------------------------------------------------ ativos
def flag_suspect_returns(df: pd.DataFrame) -> pd.Series:
    """Marca retornos diários suspeitos (regra documentada no topo do módulo)."""
    r = df["retorno"]
    nxt = df.groupby("ticker")["retorno"].shift(-1)
    gap = df.groupby("ticker")["data"].diff().dt.days
    extreme = (r > 2.0) | (r < -0.8)
    reversal = (r.abs() > 0.5) & (nxt.abs() > 0.3) & (np.sign(r) != np.sign(nxt))
    long_gap = gap > 30
    return (extreme | reversal | long_gap).fillna(False)


def assets(raw_prices: pd.DataFrame, raw_assets: pd.DataFrame) -> dict[str, pd.DataFrame]:
    p = _num(_to_dt(raw_prices.copy()), ["fechamento", "fechamento_bruto", "volume"])
    p = p[p["fechamento"] > 0].sort_values(["ticker", "data"]).drop_duplicates(["ticker", "data"])
    p["retorno"] = p.groupby("ticker")["fechamento"].pct_change()
    p["suspeito"] = flag_suspect_returns(p)
    suspects = p.loc[p["suspeito"], ["ticker", "data", "fechamento", "fechamento_bruto", "retorno"]].copy()
    p.loc[p["suspeito"], "retorno"] = np.nan
    # série encadeada pelos retornos válidos (índice de preço do ativo, base = 1º fechamento)
    first = p.groupby("ticker")["fechamento"].transform("first")
    p["preco_encadeado"] = first * (1 + p["retorno"].fillna(0.0)).groupby(p["ticker"]).cumprod()

    a = _num(raw_assets.copy(), ["vol_medio_21", "vol_atual_21", "pregoes", "codbdi"])
    a = _to_dt(_to_dt(a, "primeira_data"), "ultima_data")
    a["tipo"] = np.where(a["codbdi"] == 12, "FII", "Ação")
    a["no_universo"] = (a["vol_medio_21"] >= MIN_AVG_VOLUME) & (a["pregoes"] >= MIN_TRADING_DAYS)
    universe = a[a["no_universo"]]
    daily_set = set(universe.nlargest(MAX_ASSETS_DAILY, "vol_medio_21")["ticker"])
    a["serie_diaria"] = a["ticker"].isin(daily_set)
    a["setor"] = a["setor_atividade"].fillna("Não mapeado")
    stats = p.groupby("ticker").agg(saltos_suspeitos=("suspeito", "sum"))
    a = a.merge(stats, on="ticker", how="left")
    a["saltos_suspeitos"] = a["saltos_suspeitos"].fillna(0).astype(int)

    daily = p[p["ticker"].isin(daily_set)][["ticker", "data", "preco_encadeado", "fechamento", "volume", "retorno"]]
    daily = daily.rename(columns={"fechamento": "fechamento_ajustado", "preco_encadeado": "fechamento"})

    monthly = (
        p.set_index("data")
        .groupby("ticker")
        .resample("MS")
        .agg({"retorno": lambda s: (1 + s.dropna()).prod() - 1 if s.notna().any() else np.nan, "volume": "sum"})
        .reset_index()
        .rename(columns={"data": "mes"})
    )
    monthly = monthly[monthly["volume"] > 0]
    cols = ["ticker", "nome_empresarial", "setor", "segmento", "tipo", "cd_cvm", "primeira_data", "ultima_data",
            "pregoes", "vol_medio_21", "vol_atual_21", "no_universo", "serie_diaria", "saltos_suspeitos"]
    return {"ativos": a[cols], "precos_diario": daily, "retorno_mensal": monthly, "saltos_suspeitos": suspects}


def events() -> pd.DataFrame:
    """Catálogo de crises pesquisado (docs/eventos_pesquisa.json), com fontes."""
    import json

    from config.settings import DOCS_DIR

    data = json.loads((DOCS_DIR / "eventos_pesquisa.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(data)
    df["inicio"] = pd.to_datetime(df["inicio"])
    df["fim"] = pd.to_datetime(df["fim"])
    df["fontes"] = df["fontes"].apply(lambda f: json.dumps(f, ensure_ascii=False))
    return df[["id", "nome", "categoria", "inicio", "fim", "descricao", "fontes"]].sort_values("inicio")


def market_daily(raw: pd.DataFrame) -> pd.DataFrame:
    df = _num(_to_dt(raw.copy()), ["volume", "ativos_negociados"])
    return df.sort_values("data")


# ------------------------------------------------------------------ orquestração
def diarios() -> dict[str, pd.DataFrame]:
    """Notícias, sinais dos agentes e patrimônio simulado: passam direto (já vêm tratados do Trader)."""
    out = {}
    for nome, arq in (("noticias", "trader_noticias"), ("sinais", "trader_sinais"), ("patrimonio_agentes", "trader_patrimonio")):
        p = RAW_DIR / f"{arq}.parquet"
        df = pd.read_parquet(p) if p.exists() else pd.DataFrame()
        if nome == "noticias" and len(df):
            df["publicado"] = pd.to_datetime(df["publicado"], utc=True)
        out[nome] = df
    return out


def run() -> dict[str, pd.DataFrame]:
    ibov = ibovespa(_raw("ibov_b3"))
    eqw, amp = equal_weight(_raw("trader_indice_mercado"))
    idx = pd.concat([ibov, etfs(_raw("trader_etfs")), eqw], ignore_index=True)
    macro_d, macro_m = macro(_raw("sgs_12"), _raw("sgs_432"), _raw("sgs_433"))
    out = {
        "indice_diario": idx,
        "amplitude": amp,
        "mercado_diario": market_daily(_raw("trader_volume_mercado")),
        "macro_diario": macro_d,
        "macro_mensal": macro_m,
        "eventos": events(),
        **assets(_raw("trader_precos"), _raw("trader_ativos")),
        **diarios(),
    }
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for name, df in out.items():
        df.to_parquet(PROCESSED_DIR / f"{name}.parquet", index=False)
        log.info("processed/%s.parquet: %s linhas", name, len(df))
    return out
