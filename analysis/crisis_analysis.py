"""Crises: comportamento antes / durante / depois, queda máxima e tempo de recuperação.

Definições (para cada evento com janela [inicio, fim]):
- Referência pré-crise: maior fechamento entre 21 pregões antes do início e o fundo.
- Fundo: menor fechamento dentro de [inicio, fim + 63 pregões].
- Antes: 126 pregões até o dia anterior ao início.   Durante: início → fundo.
- Depois: fundo → 252 pregões.   Recuperação: 1º pregão após o fundo com fechamento >= referência.
A análise descreve associação temporal entre evento e preços; não demonstra causalidade.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PRE, POST, PEAK_LOOKBACK, TROUGH_SLACK = 126, 252, 21, 63


def _pos(p: pd.Series, date: pd.Timestamp) -> int:
    return int(p.index.searchsorted(pd.Timestamp(date)))


def event_metrics(prices: pd.Series, inicio, fim) -> dict | None:
    p = prices.sort_index().dropna()
    i0 = _pos(p, inicio)
    i1 = min(_pos(p, fim) + TROUGH_SLACK, len(p) - 1)
    if i0 >= len(p) or i0 < 1:
        return None
    window = p.iloc[i0: i1 + 1]
    trough_d = window.idxmin()
    it = p.index.get_loc(trough_d)
    ref_slice = p.iloc[max(0, i0 - PEAK_LOOKBACK): it + 1]
    peak_d = ref_slice.idxmax()
    peak_v = ref_slice.max()
    rec = p.iloc[it + 1:]
    rec = rec[rec >= peak_v]
    rec_d = rec.index[0] if not rec.empty else None
    pre_start = p.iloc[max(0, i0 - PRE)]
    pre_end = p.iloc[i0 - 1]
    post_end_i = min(it + POST, len(p) - 1)
    return {
        "referencia_data": peak_d,
        "referencia_nivel": float(peak_v),
        "fundo_data": trough_d,
        "fundo_nivel": float(p.loc[trough_d]),
        "queda_max": float(p.loc[trough_d] / peak_v - 1),
        "retorno_antes": float(pre_end / pre_start - 1),
        "retorno_durante": float(p.loc[trough_d] / pre_end - 1),
        "retorno_depois": float(p.iloc[post_end_i] / p.loc[trough_d] - 1),
        "depois_completo": (it + POST) < len(p),
        "pregoes_ate_fundo": int(it - p.index.get_loc(peak_d)),
        "recuperacao_data": rec_d,
        "pregoes_recuperacao": int(p.index.get_loc(rec_d) - it) if rec_d is not None else np.nan,
        "dias_corridos_recuperacao": (rec_d - trough_d).days if rec_d is not None else np.nan,
        "recuperado": rec_d is not None,
    }


def events_table(prices: pd.Series, events: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, ev in events.iterrows():
        m = event_metrics(prices, ev["inicio"], ev["fim"])
        if m:
            rows.append({"id": ev["id"], "nome": ev["nome"], "categoria": ev["categoria"], "inicio": ev["inicio"], "fim": ev["fim"], **m})
    return pd.DataFrame(rows)


def base100_path(prices: pd.Series, anchor, before: int = 63, after: int = POST) -> pd.Series:
    """Curva Base 100 com t=0 na data-âncora (índice = pregões relativos)."""
    p = prices.sort_index().dropna()
    i = _pos(p, anchor)
    if i >= len(p):
        return pd.Series(dtype=float)
    seg = p.iloc[max(0, i - before): min(len(p), i + after + 1)]
    out = seg / p.iloc[i] * 100
    out.index = np.arange(len(seg)) - (i - max(0, i - before))
    return out
