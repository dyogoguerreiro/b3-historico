"""Drawdown, máximo drawdown, episódios de queda e tempo de recuperação."""
from __future__ import annotations

import numpy as np
import pandas as pd


def drawdown(prices: pd.Series) -> pd.Series:
    """DD_t = P_t / max(P_0..P_t) - 1 (sempre <= 0)."""
    p = prices.sort_index().dropna()
    return (p / p.cummax() - 1).rename("drawdown")


def max_drawdown(prices: pd.Series) -> float:
    dd = drawdown(prices)
    return float(dd.min()) if not dd.empty else np.nan


def classify_decline(depth: float) -> str:
    """Correção: queda de 10% a 20% desde o topo; bear: >= 20%; abaixo de 10%: recuo."""
    d = abs(depth)
    if d >= 0.20:
        return "Bear market (≥20%)"
    if d >= 0.10:
        return "Correção (10–20%)"
    return "Recuo (<10%)"


def drawdown_episodes(prices: pd.Series, min_depth: float = 0.10) -> pd.DataFrame:
    """Episódios topo → fundo → recuperação com profundidade >= min_depth.

    Um episódio começa no último topo histórico antes da queda e termina quando o preço
    volta ao nível do topo (recuperação). Episódio sem recuperação fica em aberto.
    """
    p = prices.sort_index().dropna()
    if p.empty:
        return pd.DataFrame()
    peak_val = p.iloc[0]
    peak_date = p.index[0]
    trough_val, trough_date = peak_val, peak_date
    in_dd = False
    rows = []
    pos = {d: i for i, d in enumerate(p.index)}

    def _close(recovery_date):
        depth = trough_val / peak_val - 1
        if depth <= -min_depth:
            rows.append(
                {
                    "topo": peak_date,
                    "fundo": trough_date,
                    "recuperacao": recovery_date,
                    "profundidade": depth,
                    "pregoes_ate_fundo": pos[trough_date] - pos[peak_date],
                    "pregoes_recuperacao": (pos[recovery_date] - pos[trough_date]) if recovery_date is not None else np.nan,
                    "pregoes_total": (pos[recovery_date] - pos[peak_date]) if recovery_date is not None else np.nan,
                    "dias_corridos_total": (recovery_date - peak_date).days if recovery_date is not None else np.nan,
                    "recuperado": recovery_date is not None,
                    "tipo": classify_decline(depth),
                }
            )

    for date, val in p.items():
        if val >= peak_val:
            if in_dd:
                _close(date)
                in_dd = False
            peak_val, peak_date = val, date
            trough_val, trough_date = val, date
        else:
            in_dd = True
            if val < trough_val:
                trough_val, trough_date = val, date
    if in_dd:
        _close(None)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["recuperacao"] = pd.to_datetime(df["recuperacao"])
    return df


def recovery_from(prices: pd.Series, start: pd.Timestamp, level: float) -> pd.Timestamp | None:
    """Primeira data após `start` em que o preço alcança `level`."""
    p = prices.sort_index()
    after = p[(p.index > start) & (p >= level)]
    return after.index[0] if not after.empty else None
