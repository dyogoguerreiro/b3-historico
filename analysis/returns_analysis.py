"""Retornos: diário, mensal, anual, acumulado, CAGR, rankings e sequências."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config.settings import TRADING_DAYS

MONTHS_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def daily_returns(prices: pd.Series) -> pd.Series:
    return prices.sort_index().pct_change().dropna()


def period_returns(prices: pd.Series, freq: str) -> pd.Series:
    """Retorno por período usando o último fechamento de cada período.

    O 1º período usa o primeiro fechamento disponível como base (período parcial).
    freq: "ME" (mensal) ou "YE" (anual).
    """
    prices = prices.sort_index().dropna()
    last = prices.resample(freq).last().dropna()
    base = last.shift(1)
    base.iloc[0] = prices.iloc[0]
    return (last / base - 1).rename("retorno")


def cumulative_return(prices: pd.Series) -> pd.Series:
    prices = prices.sort_index().dropna()
    return prices / prices.iloc[0] - 1


def total_return(prices: pd.Series) -> float:
    prices = prices.dropna()
    return float(prices.iloc[-1] / prices.iloc[0] - 1) if len(prices) > 1 else np.nan


def cagr(prices: pd.Series) -> float:
    """Taxa composta anual (anos corridos = dias / 365,25)."""
    prices = prices.sort_index().dropna()
    if len(prices) < 2:
        return np.nan
    years = (prices.index[-1] - prices.index[0]).days / 365.25
    if years <= 0:
        return np.nan
    return float((prices.iloc[-1] / prices.iloc[0]) ** (1 / years) - 1)


def annualize_return(mean_daily: float) -> float:
    return float((1 + mean_daily) ** TRADING_DAYS - 1)


def annual_table(prices: pd.Series) -> pd.DataFrame:
    y = period_returns(prices, "YE")
    out = pd.DataFrame({"ano": y.index.year, "retorno": y.values})
    first_year = prices.dropna().index.min().year
    last_date = prices.dropna().index.max()
    out["parcial"] = (out["ano"] == first_year) & (prices.dropna().index.min().month > 1)
    out.loc[out["ano"] == last_date.year, "parcial"] = last_date < pd.Timestamp(year=last_date.year, month=12, day=20)
    return out


def monthly_matrix(prices: pd.Series) -> pd.DataFrame:
    """Matriz ano × mês (+ coluna Ano) com retornos — base do heatmap."""
    m = period_returns(prices, "ME")
    df = pd.DataFrame({"ano": m.index.year, "mes": m.index.month, "retorno": m.values})
    mat = df.pivot(index="ano", columns="mes", values="retorno").reindex(columns=range(1, 13))
    mat.columns = MONTHS_PT
    mat["Ano"] = annual_table(prices).set_index("ano")["retorno"]
    return mat


def rank_periods(returns: pd.Series, n: int = 10, best: bool = True) -> pd.Series:
    r = returns.dropna()
    return r.nlargest(n) if best else r.nsmallest(n)


def streaks(returns: pd.Series) -> pd.DataFrame:
    """Sequências consecutivas de retornos positivos/negativos (zero encerra a sequência)."""
    r = returns.dropna()
    if r.empty:
        return pd.DataFrame(columns=["sinal", "inicio", "fim", "periodos", "retorno"])
    sign = np.sign(r).astype(int)
    group = (sign != sign.shift()).cumsum()
    rows = []
    for _, seg in r.groupby(group):
        s = int(np.sign(seg.iloc[0]))
        if s == 0:
            continue
        rows.append(
            {
                "sinal": "alta" if s > 0 else "baixa",
                "inicio": seg.index[0],
                "fim": seg.index[-1],
                "periodos": len(seg),
                "retorno": float((1 + seg).prod() - 1),
            }
        )
    return pd.DataFrame(rows)


def longest_streak(returns: pd.Series, sign: str) -> pd.Series | None:
    s = streaks(returns)
    s = s[s["sinal"] == sign]
    if s.empty:
        return None
    return s.sort_values(["periodos", "retorno"], ascending=[False, sign == "alta"]).iloc[0]


def rolling_window_extremes(prices: pd.Series, window: int = TRADING_DAYS, n: int = 10, best: bool = True) -> pd.DataFrame:
    """Maiores altas/quedas em janelas móveis (ex.: 252 pregões), sem sobreposição entre os resultados."""
    p = prices.sort_index().dropna()
    r = (p / p.shift(window) - 1).dropna()
    order = r.sort_values(ascending=not best)
    picked: list[pd.Timestamp] = []
    pos = {d: i for i, d in enumerate(p.index)}
    for end in order.index:
        if all(abs(pos[end] - pos[e]) >= window for e in picked):
            picked.append(end)
        if len(picked) == n:
            break
    rows = [{"inicio": p.index[pos[e] - window], "fim": e, "retorno": float(r[e])} for e in picked]
    return pd.DataFrame(rows)
