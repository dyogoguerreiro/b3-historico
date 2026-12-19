"""Visão geral e comparações entre períodos/regimes."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.drawdown_analysis import max_drawdown
from analysis.returns_analysis import annual_table, cagr, period_returns, total_return
from analysis.volatility_analysis import annualized_vol, sharpe


def fact_sheet(prices: pd.Series, rf_daily: pd.Series | None = None) -> dict[str, float]:
    p = prices.sort_index().dropna()
    if len(p) < 2:
        return {}
    r = p.pct_change().dropna()
    m = period_returns(p, "ME")
    years = annual_table(p)
    full = years[~years["parcial"]]
    return {
        "inicio": p.index[0],
        "fim": p.index[-1],
        "pregoes": len(p),
        "retorno_total": total_return(p),
        "cagr": cagr(p),
        "vol_anual": annualized_vol(r),
        "max_drawdown": max_drawdown(p),
        "sharpe": sharpe(r, rf_daily),
        "pct_meses_positivos": float((m > 0).mean()) if len(m) else np.nan,
        "melhor_ano": int(full.loc[full["retorno"].idxmax(), "ano"]) if not full.empty else None,
        "melhor_ano_ret": float(full["retorno"].max()) if not full.empty else np.nan,
        "pior_ano": int(full.loc[full["retorno"].idxmin(), "ano"]) if not full.empty else None,
        "pior_ano_ret": float(full["retorno"].min()) if not full.empty else np.nan,
        "maxima": float(p.max()),
        "data_maxima": p.idxmax(),
    }


def real_index(prices: pd.Series, ipca_monthly: pd.Series) -> pd.Series:
    """Índice deflacionado pelo IPCA (preços de hoje). Inflação do mês aplicada no fim do mês."""
    p = prices.sort_index().dropna()
    defl = (1 + ipca_monthly.sort_index()).cumprod()
    defl.index = defl.index + pd.offsets.MonthEnd(0)
    d = defl.reindex(p.index, method="ffill").bfill()
    return p / d * d.iloc[-1]


def rebase(prices: pd.Series, start=None, end=None) -> pd.Series:
    p = prices.sort_index().loc[start:end].dropna()
    if p.empty:
        return p
    out = p / p.iloc[0] * 100
    out.index = (out.index - out.index[0]).days  # dias corridos desde o início
    return out


def regime_labels(macro_monthly: pd.DataFrame, col: str, high: str, low: str) -> pd.Series:
    """Classifica cada mês acima/abaixo da mediana histórica da variável (critério explícito)."""
    s = macro_monthly.set_index("mes")[col].dropna()
    med = s.median()
    return pd.Series(np.where(s > med, high, low), index=s.index, name=col), med


def returns_by_regime(prices: pd.Series, labels: pd.Series) -> pd.DataFrame:
    m = period_returns(prices, "ME")
    m.index = m.index.to_period("M").to_timestamp()
    df = pd.DataFrame({"retorno": m}).join(labels.rename("regime"), how="inner")
    g = df.groupby("regime")["retorno"]
    return pd.DataFrame(
        {
            "meses": g.size(),
            "retorno_medio_mes": g.mean(),
            "retorno_mediano_mes": g.median(),
            "pct_meses_positivos": g.apply(lambda s: (s > 0).mean()),
            "vol_anual": g.std() * np.sqrt(12),
            "retorno_anualizado": g.apply(lambda s: (1 + s).prod() ** (12 / len(s)) - 1),
        }
    ).reset_index()


def cagr_cdi(cdi_daily: pd.Series, index: pd.DatetimeIndex) -> float:
    """CAGR do CDI no mesmo intervalo de datas (benchmark de renda fixa)."""
    if len(index) < 2:
        return np.nan
    sub = cdi_daily.sort_index().loc[index[0]: index[-1]].iloc[1:]
    years = (index[-1] - index[0]).days / 365.25
    return float((1 + sub).prod() ** (1 / years) - 1) if years > 0 and len(sub) else np.nan


def cdi_index(cdi_daily: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """CDI acumulado reindexado às datas da série (base 100 no primeiro dia)."""
    sub = cdi_daily.sort_index().loc[index[0]: index[-1]]
    acc = (1 + sub).cumprod()
    acc = acc / acc.iloc[0] * 100
    return acc.reindex(index, method="ffill")
