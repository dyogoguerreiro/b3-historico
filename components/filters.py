"""Barra lateral: marca, filtros globais (período, série base) e controles de exibição.

Os valores ficam em st.session_state para que todas as páginas usem o mesmo recorte.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd
import streamlit as st

SERIES_LABELS = {
    "IBOV": "Ibovespa (oficial B3)",
    "EQW": "Índice igual-ponderado (Trader)",
    "BOVA11": "BOVA11 (ETF)",
    "PIBB11": "PIBB11 (ETF IBrX-50)",
    "SMAL11": "SMAL11 (ETF Small Caps)",
}
PRESETS = {"1A": 1, "5A": 5, "10A": 10, "Máx": None}


@dataclass(frozen=True)
class GlobalFilters:
    start: date
    end: date
    log_scale: bool
    serie: str

    @property
    def ts(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        return pd.Timestamp(self.start), pd.Timestamp(self.end)


def brand() -> None:
    st.sidebar.markdown(
        '<div class="sb-brand"><div class="logo">B3</div><div><div class="name">B3 · Histórico</div>'
        '<div class="sub">Altas, baixas, crises e ciclos</div></div></div>',
        unsafe_allow_html=True,
    )


def section(title: str) -> None:
    st.sidebar.markdown(f'<div class="sb-section">{title}</div>', unsafe_allow_html=True)


def _apply_preset(min_d: date, max_d: date) -> None:
    years = PRESETS.get(st.session_state.get("preset"))
    start = min_d if years is None else max((pd.Timestamp(max_d) - pd.DateOffset(years=years)).date(), min_d)
    st.session_state["periodo"] = (start, max_d)


def global_filters(min_d: date, max_d: date) -> GlobalFilters:
    ss = st.session_state
    ss.setdefault("periodo", (min_d, max_d))
    ss.setdefault("preset", "Máx")
    ss.setdefault("escala", "Log")
    ss.setdefault("serie", "IBOV")

    section("Filtros globais")
    st.sidebar.segmented_control("Atalho de período", list(PRESETS), key="preset", on_change=_apply_preset, args=(min_d, max_d),
                                 label_visibility="collapsed")
    per = st.sidebar.date_input("Período de análise", key="periodo", min_value=min_d, max_value=max_d, format="DD/MM/YYYY")
    if isinstance(per, (tuple, list)) and len(per) == 2:
        start, end = per
    else:  # usuário ainda escolhendo a data final
        start, end = ss.get("_last_period", (min_d, max_d))
    if start > end:
        start, end = end, start
    if (pd.Timestamp(end) - pd.Timestamp(start)).days < 60:
        st.sidebar.caption("Período mínimo de 60 dias — ajustado automaticamente.")
        start = max(min_d, (pd.Timestamp(end) - pd.Timedelta(days=60)).date())
    ss["_last_period"] = (start, end)

    st.sidebar.selectbox("Série de referência", list(SERIES_LABELS), format_func=SERIES_LABELS.get, key="serie",
                         help="Ibovespa oficial é a referência. As demais servem para comparação e conferência.")

    section("Exibição")
    st.sidebar.segmented_control("Escala dos preços", ["Linear", "Log"], key="escala")
    return GlobalFilters(start=start, end=end, log_scale=ss.get("escala") == "Log", serie=ss.get("serie") or "IBOV")


def slice_series(s: pd.Series, f: GlobalFilters) -> pd.Series:
    a, b = f.ts
    return s.loc[a:b]
