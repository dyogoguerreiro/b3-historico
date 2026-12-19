"""Contexto compartilhado pelos dashboards (filtros + séries já recortadas)."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components import data
from components.filters import SERIES_LABELS, GlobalFilters

SOURCES = "B3 (Ibovespa oficial) · Banco Central/SGS (CDI, Selic, IPCA) · banco Trader (COTAHIST B3, CVM)"


@dataclass
class Ctx:
    f: GlobalFilters
    serie: str
    label: str
    full: pd.Series  # série completa (para contexto histórico)
    s: pd.Series  # série recortada no período
    cdi: pd.Series
    updated: str


def ctx() -> Ctx:
    f: GlobalFilters = st.session_state["gf"]
    full = data.index_series(f.serie)
    a, b = f.ts
    s = full.loc[a:b]
    if len(s) < 30:
        st.warning(f"A série {SERIES_LABELS.get(f.serie, f.serie)} tem poucos dados no período escolhido "
                   f"(disponível desde {full.index.min():%d/%m/%Y}). Exibindo o Ibovespa.")
        full = data.index_series("IBOV")
        s = full.loc[a:b]
        serie = "IBOV"
    else:
        serie = f.serie
    return Ctx(f=f, serie=serie, label=SERIES_LABELS.get(serie, serie), full=full, s=s, cdi=data.cdi_daily(), updated=data.last_update())


def meta(c: Ctx) -> dict[str, str]:
    return {"Série": c.serie, "Período": f"{c.s.index.min():%d/%m/%Y} → {c.s.index.max():%d/%m/%Y}", "Pregões": f"{len(c.s):,}".replace(",", ".")}
