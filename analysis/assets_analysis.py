"""Ativos: métricas por ativo, comparação em janela comum, correlação e setores.

Tratamento de ativos com datas diferentes:
- Rankings: métricas anualizadas na janela própria de cada ativo, exigindo >= 252 pregões
  e cobertura >= 90% dos pregões do mercado nesse intervalo.
- Comparações (Base 100 e correlação): apenas a interseção de datas (janela comum).
Retornos de ativos são de PREÇO (o Trader não inclui dividendos/JCP).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.drawdown_analysis import max_drawdown
from analysis.returns_analysis import cagr
from analysis.volatility_analysis import annualized_vol, sharpe
from config.settings import MIN_TRADING_DAYS

MIN_COVERAGE = 0.90


def wide_prices(long: pd.DataFrame, value: str = "fechamento") -> pd.DataFrame:
    return long.pivot(index="data", columns="ticker", values=value).sort_index()


def asset_metrics(wide: pd.DataFrame, market_days: pd.DatetimeIndex, rf_daily: pd.Series | None = None) -> pd.DataFrame:
    rows = []
    for t in wide.columns:
        p = wide[t].dropna()
        if len(p) < MIN_TRADING_DAYS:
            continue
        expected = ((market_days >= p.index[0]) & (market_days <= p.index[-1])).sum()
        coverage = len(p) / expected if expected else np.nan
        r = p.pct_change().dropna()
        rows.append(
            {
                "ticker": t,
                "inicio": p.index[0],
                "fim": p.index[-1],
                "pregoes": len(p),
                "cobertura": coverage,
                "retorno_total": float(p.iloc[-1] / p.iloc[0] - 1),
                "cagr": cagr(p),
                "vol_anual": annualized_vol(r),
                "sharpe": sharpe(r, rf_daily),
                "max_drawdown": max_drawdown(p),
                "valido": coverage >= MIN_COVERAGE,
            }
        )
    return pd.DataFrame(rows)


def common_window(wide: pd.DataFrame) -> pd.DataFrame:
    """Recorta para a janela em que todos os ativos têm cotação (interseção)."""
    starts = wide.apply(lambda s: s.first_valid_index())
    ends = wide.apply(lambda s: s.last_valid_index())
    if starts.isna().any():
        wide = wide.loc[:, starts.notna()]
        starts, ends = starts.dropna(), ends.dropna()
    return wide.loc[starts.max(): ends.min()]


def normalize_base100(wide: pd.DataFrame) -> pd.DataFrame:
    w = wide.ffill(limit=5)  # só preenche feriados/pregões sem negócio curtos para o gráfico
    first = w.apply(lambda s: s.loc[s.first_valid_index()] if s.first_valid_index() is not None else np.nan)
    return w / first * 100


def correlation(wide: pd.DataFrame, min_periods: int = 126) -> pd.DataFrame:
    return wide.pct_change().corr(min_periods=min_periods)


def sector_summary(metrics: pd.DataFrame, assets: pd.DataFrame) -> pd.DataFrame:
    m = metrics[metrics["valido"]]
    if "setor" not in m.columns:
        m = m.merge(assets[["ticker", "setor"]], on="ticker", how="left")
    m = m[m["setor"].notna() & (m["setor"] != "Não mapeado")]
    g = m.groupby("setor")
    return (
        pd.DataFrame(
            {
                "ativos": g.size(),
                "cagr_mediano": g["cagr"].median(),
                "vol_mediana": g["vol_anual"].median(),
                "sharpe_mediano": g["sharpe"].median(),
                "mdd_mediano": g["max_drawdown"].median(),
            }
        )
        .reset_index()
        .sort_values("cagr_mediano", ascending=False)
    )


def sector_monthly_index(monthly: pd.DataFrame, assets: pd.DataFrame, min_assets: int = 3) -> pd.DataFrame:
    """Índice setorial igual-ponderado a partir dos retornos mensais (média dos ativos do setor no mês)."""
    m = monthly.merge(assets[["ticker", "setor"]], on="ticker")
    m = m[m["setor"] != "Não mapeado"]
    g = m.groupby(["setor", "mes"])["retorno"].agg(["mean", "count"]).reset_index()
    g = g[g["count"] >= min_assets]
    g["indice"] = g.groupby("setor")["mean"].transform(lambda s: 100 * (1 + s).cumprod())
    return g.rename(columns={"mean": "retorno", "count": "ativos"})


def monthly_metrics(monthly: pd.DataFrame, start, end, cdi_monthly: pd.Series | None = None, min_months: int = 12) -> pd.DataFrame:
    """Métricas por ativo a partir de retornos MENSAIS (universo inteiro, leve para o app).

    Exige >= min_months meses com retorno e cobertura >= 90% dos meses entre o 1º e o último.
    Vol. anualizada = σ mensal × √12; Sharpe usa o CDI mensal; MDD sobre o índice mensal.
    """
    m = monthly[(monthly["mes"] >= pd.Timestamp(start)) & (monthly["mes"] <= pd.Timestamp(end))].dropna(subset=["retorno"])
    rows = []
    for t, g in m.groupby("ticker"):
        g = g.sort_values("mes")
        n = len(g)
        if n < min_months:
            continue
        span = (g["mes"].iloc[-1].year - g["mes"].iloc[0].year) * 12 + g["mes"].iloc[-1].month - g["mes"].iloc[0].month + 1
        r = g.set_index("mes")["retorno"]
        idx = (1 + r).cumprod()
        ex = r - (cdi_monthly.reindex(r.index).fillna(0) if cdi_monthly is not None else 0)
        sd = ex.std(ddof=1)
        rows.append({
            "ticker": t,
            "inicio": g["mes"].iloc[0],
            "fim": g["mes"].iloc[-1],
            "meses": n,
            "cobertura": n / span,
            "retorno_total": float(idx.iloc[-1] - 1),
            "cagr": float(idx.iloc[-1] ** (12 / n) - 1),
            "vol_anual": float(r.std(ddof=1) * np.sqrt(12)),
            "sharpe": float(ex.mean() / sd * np.sqrt(12)) if sd > 0 else np.nan,
            "max_drawdown": float((idx / idx.cummax() - 1).min()),
            "volume_medio_mes": float(g["volume"].mean()),
            "valido": n / span >= MIN_COVERAGE,
        })
    return pd.DataFrame(rows)
