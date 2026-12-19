"""Volatilidade e risco: σ anualizada, volatilidade móvel, Sharpe/Sortino com CDI, VaR/CVaR,
assimetria, curtose e teste de normalidade."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from analysis.drawdown_analysis import max_drawdown
from config.settings import TRADING_DAYS


def annualized_vol(returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    r = returns.dropna()
    return float(r.std(ddof=1) * np.sqrt(periods)) if len(r) > 1 else np.nan


def rolling_vol(returns: pd.Series, windows=(30, 90, 252)) -> pd.DataFrame:
    r = returns.dropna()
    return pd.DataFrame({f"vol_{w}d": r.rolling(w).std() * np.sqrt(TRADING_DAYS) for w in windows})


def excess_returns(returns: pd.Series, rf_daily: pd.Series | None) -> pd.Series:
    r = returns.dropna()
    if rf_daily is None:
        return r
    rf = rf_daily.reindex(r.index).ffill()
    return (r - rf).dropna()


def sharpe(returns: pd.Series, rf_daily: pd.Series | None = None) -> float:
    """Sharpe anualizado = média(r - rf) / σ(r - rf) × √252 (rf = CDI diário)."""
    ex = excess_returns(returns, rf_daily)
    sd = ex.std(ddof=1)
    return float(ex.mean() / sd * np.sqrt(TRADING_DAYS)) if len(ex) > 1 and sd > 0 else np.nan


def sortino(returns: pd.Series, rf_daily: pd.Series | None = None) -> float:
    ex = excess_returns(returns, rf_daily)
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean())
    return float(ex.mean() / downside * np.sqrt(TRADING_DAYS)) if downside > 0 else np.nan


def var_cvar(returns: pd.Series, level: float = 0.95) -> tuple[float, float]:
    """VaR e CVaR históricos de 1 dia (valores negativos = perda)."""
    r = returns.dropna()
    if r.empty:
        return np.nan, np.nan
    var = float(np.quantile(r, 1 - level))
    cvar = float(r[r <= var].mean())
    return var, cvar


def moments(returns: pd.Series) -> dict[str, float]:
    r = returns.dropna()
    jb = stats.jarque_bera(r) if len(r) > 2 else None
    return {
        "media": float(r.mean()),
        "desvio": float(r.std(ddof=1)),
        "assimetria": float(stats.skew(r, bias=False)),
        "curtose_excesso": float(stats.kurtosis(r, fisher=True, bias=False)),
        "jarque_bera": float(jb.statistic) if jb else np.nan,
        "jb_pvalor": float(jb.pvalue) if jb else np.nan,
    }


def risk_summary(prices: pd.Series, rf_daily: pd.Series | None = None) -> dict[str, float]:
    r = prices.sort_index().pct_change().dropna()
    var95, cvar95 = var_cvar(r, 0.95)
    var99, cvar99 = var_cvar(r, 0.99)
    out = {
        "vol_diaria": float(r.std(ddof=1)),
        "vol_anual": annualized_vol(r),
        "max_drawdown": max_drawdown(prices),
        "sharpe": sharpe(r, rf_daily),
        "sortino": sortino(r, rf_daily),
        "var95": var95,
        "cvar95": cvar95,
        "var99": var99,
        "cvar99": cvar99,
    }
    out |= moments(r)
    return out


def risk_by_group(prices: pd.Series, labels: pd.Series, rf_daily: pd.Series | None = None) -> pd.DataFrame:
    """Tabela de risco por grupo (década, ciclo...). labels: série indexada por data."""
    p = prices.sort_index().dropna()
    lab = labels.reindex(p.index)
    rows = []
    for g, idx in p.groupby(lab).groups.items():
        sub = p.loc[idx]
        if len(sub) < 20:
            continue
        r = sub.pct_change().dropna()
        rows.append(
            {
                "grupo": g,
                "inicio": sub.index[0],
                "fim": sub.index[-1],
                "pregoes": len(sub),
                "retorno": float(sub.iloc[-1] / sub.iloc[0] - 1),
                "vol_anual": annualized_vol(r),
                "max_drawdown": max_drawdown(sub),
                "sharpe": sharpe(r, rf_daily),
                "var95": var_cvar(r)[0],
                "assimetria": float(stats.skew(r, bias=False)),
                "curtose_excesso": float(stats.kurtosis(r, bias=False)),
            }
        )
    return pd.DataFrame(rows)


def decade_labels(index: pd.DatetimeIndex) -> pd.Series:
    dec = (index.year // 10) * 10
    return pd.Series([f"{d}s" for d in dec], index=index)
