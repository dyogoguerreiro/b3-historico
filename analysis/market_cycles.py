"""Ciclos de mercado com critérios explícitos.

1. Bull/Bear — regra dos 20% (datação de topos e fundos, Pagan & Sossounov simplificada):
   um bear vai de um topo até o fundo seguinte com queda >= 20%; um bull vai de um fundo
   até o topo seguinte com alta >= 20%. Os pontos de virada só são confirmados depois do
   movimento de 20% (o último trecho fica "em andamento").
2. Recuperação — trecho do bull entre o fundo do bear e a data em que o índice volta ao
   topo anterior.
3. Consolidação — janelas de 126 pregões com amplitude (máx/mín - 1) < 15% e retorno
   entre -10% e +10%; janelas sobrepostas são unidas.
4. Alta volatilidade — volatilidade de 63 pregões acima do percentil 90 da própria série.
5. (Conferência) K-Means com retorno e volatilidade de 63 pregões, para comparar com as regras.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config.settings import TRADING_DAYS


def turning_points(prices: pd.Series, threshold: float = 0.20) -> pd.DataFrame:
    p = prices.sort_index().dropna()
    if len(p) < 2:
        return pd.DataFrame(columns=["data", "nivel", "tipo"])
    points: list[tuple[pd.Timestamp, float, str]] = []
    hi_d, hi_v = p.index[0], p.iloc[0]
    lo_d, lo_v = p.index[0], p.iloc[0]
    state = None  # "up" procura topo; "down" procura fundo
    for d, v in p.items():
        if state in (None, "up") and v > hi_v:
            hi_d, hi_v = d, v
        if state in (None, "down") and v < lo_v:
            lo_d, lo_v = d, v
        if state in (None, "up") and v <= hi_v * (1 - threshold):
            if state is None:
                points.append((p.index[0], p.iloc[0], "início"))
            points.append((hi_d, hi_v, "topo"))
            state, lo_d, lo_v = "down", d, v
        elif state in (None, "down") and v >= lo_v * (1 + threshold):
            if state is None:
                points.append((p.index[0], p.iloc[0], "início"))
            points.append((lo_d, lo_v, "fundo"))
            state, hi_d, hi_v = "up", d, v
    # ponto final (trecho em andamento)
    points.append((p.index[-1], p.iloc[-1], "atual"))
    df = pd.DataFrame(points, columns=["data", "nivel", "tipo"]).drop_duplicates("data", keep="last")
    return df.reset_index(drop=True)


def bull_bear_phases(prices: pd.Series, threshold: float = 0.20) -> pd.DataFrame:
    p = prices.sort_index().dropna()
    tp = turning_points(p, threshold)
    rows = []
    for i in range(len(tp) - 1):
        a, b = tp.iloc[i], tp.iloc[i + 1]
        if a["tipo"] == "topo":
            fase = "Bear"
        elif a["tipo"] == "fundo":
            fase = "Bull"
        else:  # trecho inicial antes da 1ª virada
            fase = "Bull" if b["tipo"] == "topo" else "Bear"
        seg = p.loc[a["data"]: b["data"]]
        r = seg.pct_change().dropna()
        rows.append(
            {
                "fase": fase,
                "inicio": a["data"],
                "fim": b["data"],
                "pregoes": len(seg) - 1,
                "retorno": float(b["nivel"] / a["nivel"] - 1),
                "vol_anual": float(r.std() * np.sqrt(TRADING_DAYS)) if len(r) > 1 else np.nan,
                "em_andamento": b["tipo"] == "atual",
            }
        )
    df = pd.DataFrame(rows)
    # trecho inicial artificial (antes da 1ª virada) com menos de 5 pregões é descartado
    if len(df) > 1 and df.iloc[0]["pregoes"] < 5:
        df = df.iloc[1:].reset_index(drop=True)
    return df


def recovery_phases(prices: pd.Series, phases: pd.DataFrame) -> pd.DataFrame:
    """Do fundo de cada bear até reconquistar o topo que o originou."""
    p = prices.sort_index().dropna()
    rows = []
    for _, bear in phases[phases["fase"] == "Bear"].iterrows():
        if bear["em_andamento"]:
            continue
        peak = p.loc[bear["inicio"]]
        after = p[(p.index > bear["fim"]) & (p >= peak)]
        end = after.index[0] if not after.empty else p.index[-1]
        rows.append(
            {
                "fase": "Recuperação",
                "inicio": bear["fim"],
                "fim": end,
                "pregoes": int(((p.index > bear["fim"]) & (p.index <= end)).sum()),
                "retorno": float(p.loc[end] / p.loc[bear["fim"]] - 1),
                "recuperou_topo": not after.empty,
            }
        )
    return pd.DataFrame(rows)


def _merge_flags(flags: pd.Series, label: str, min_len: int = 1) -> pd.DataFrame:
    f = flags.fillna(False).astype(bool)
    grp = (f != f.shift()).cumsum()
    rows = []
    for _, seg in f.groupby(grp):
        if seg.iloc[0] and len(seg) >= min_len:
            rows.append({"fase": label, "inicio": seg.index[0], "fim": seg.index[-1], "pregoes": len(seg)})
    return pd.DataFrame(rows)


def consolidation_phases(prices: pd.Series, window: int = 126, max_range: float = 0.15, max_abs_ret: float = 0.10) -> pd.DataFrame:
    p = prices.sort_index().dropna()
    hi = p.rolling(window).max()
    lo = p.rolling(window).min()
    ret = p / p.shift(window - 1) - 1
    ok_end = ((hi / lo - 1) < max_range) & (ret.abs() < max_abs_ret)
    # marca todos os dias cobertos por alguma janela válida
    covered = ok_end[::-1].astype(float).rolling(window, min_periods=1).max()[::-1].astype(bool)
    return _merge_flags(covered, "Consolidação", min_len=window)


def high_vol_phases(prices: pd.Series, window: int = 63, pct: float = 0.90) -> tuple[pd.DataFrame, float]:
    r = prices.sort_index().pct_change()
    vol = r.rolling(window).std() * np.sqrt(TRADING_DAYS)
    thr = float(vol.quantile(pct))
    return _merge_flags(vol > thr, "Alta volatilidade", min_len=5), thr


def current_phase(phases: pd.DataFrame) -> pd.Series | None:
    return phases.iloc[-1] if not phases.empty else None


def kmeans_regimes(prices: pd.Series, k: int = 3, window: int = 63, seed: int = 42) -> pd.DataFrame:
    """Agrupamento não supervisionado (conferência) em retorno e volatilidade de 63 pregões."""
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler

    p = prices.sort_index().dropna()
    r = p.pct_change()
    feats = pd.DataFrame(
        {"ret": p / p.shift(window) - 1, "vol": r.rolling(window).std() * np.sqrt(TRADING_DAYS)}
    ).dropna()
    x = StandardScaler().fit_transform(feats.values)
    km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)
    feats["cluster"] = km.labels_
    # nomeia clusters pela média: maior retorno = "Alta", maior vol = "Estresse"
    centers = feats.groupby("cluster")[["ret", "vol"]].mean()
    names = {}
    names[centers["vol"].idxmax()] = "Estresse (alta vol.)"
    rest = centers.drop(index=list(names))
    names[rest["ret"].idxmax()] = "Alta"
    for c in centers.index:
        names.setdefault(c, "Lateral/Baixa")
    feats["regime"] = feats["cluster"].map(names)
    return feats
