"""Carregadores com cache (st.cache_data) usados pelos dashboards."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from database import repository as repo

TTL = 6 * 3600


@st.cache_data(ttl=TTL, show_spinner=False)
def table(name: str) -> pd.DataFrame:
    return repo.load_table(name)


@st.cache_data(ttl=TTL, show_spinner=False)
def index_series(serie: str = "IBOV") -> pd.Series:
    df = table("fato_indice_diario")
    s = df[df["serie"] == serie].set_index("data")["fechamento"].sort_index().astype(float)
    s.name = serie
    return s


@st.cache_data(ttl=TTL, show_spinner=False)
def cdi_daily() -> pd.Series:
    return table("fato_macro_diario").set_index("data")["cdi_dia"].sort_index().astype(float)


@st.cache_data(ttl=TTL, show_spinner=False)
def macro_monthly() -> pd.DataFrame:
    return table("fato_macro_mensal").sort_values("mes")


@st.cache_data(ttl=TTL, show_spinner=False)
def events() -> pd.DataFrame:
    ev = table("dim_evento").sort_values("inicio").reset_index(drop=True)
    ev["fontes"] = ev["fontes"].apply(lambda f: json.loads(f) if isinstance(f, str) else (f or []))
    return ev


@st.cache_data(ttl=TTL, show_spinner=False)
def assets() -> pd.DataFrame:
    return table("dim_ativo")


@st.cache_data(ttl=TTL, show_spinner=False)
def asset_prices(tickers: tuple[str, ...], start, end) -> pd.DataFrame:
    return repo.load_asset_prices(list(tickers), start, end)


@st.cache_data(ttl=TTL, show_spinner=False)
def last_update() -> str:
    try:
        meta = table("meta_carga")
        if not meta.empty:
            return meta["executado_em"].max().strftime("%d/%m/%Y %H:%M")
    except Exception:  # noqa: BLE001
        pass
    rep = repo.quality_report()
    if rep.get("executado_em"):
        return pd.Timestamp(rep["executado_em"]).strftime("%d/%m/%Y %H:%M")
    return "—"
