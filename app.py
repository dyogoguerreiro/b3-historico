"""B3 · Análise Histórica — ponto de entrada do Streamlit (multipágina).

Execução local:  streamlit run app.py
"""
from __future__ import annotations

import logging

import streamlit as st

st.set_page_config(
    page_title="B3 · Análise Histórica",
    page_icon="assets/images/favicon.png",
    layout="wide",
    initial_sidebar_state="auto",
)

from components import data  # noqa: E402
from components.filters import global_filters  # noqa: E402
from components.layout import inject_css  # noqa: E402
from dashboards import agents, assets, comparisons, crises, cycles, highs_lows, methodology, news, overview, risk  # noqa: E402
from database.repository import DataUnavailable  # noqa: E402

logging.basicConfig(level=logging.INFO)
inject_css()
st.logo("assets/images/logo.svg", size="large")

try:
    ibov = data.index_series("IBOV")
except DataUnavailable:
    st.error("Os dados não estão disponíveis no momento. Tente novamente em alguns minutos.")
    st.stop()

pages = {
    "Mercado": [
        st.Page(overview.render, title="Visão geral", icon=":material/monitoring:", url_path="visao-geral", default=True),
        st.Page(highs_lows.render, title="Altas e baixas", icon=":material/swap_vert:", url_path="altas-baixas"),
        st.Page(crises.render, title="Crises e eventos", icon=":material/warning:", url_path="crises"),
    ],
    "Dia a dia": [
        st.Page(news.render, title="Notícias", icon=":material/newspaper:", url_path="noticias"),
        st.Page(agents.render, title="Sinais dos agentes", icon=":material/smart_toy:", url_path="agentes"),
    ],
    "Risco e ciclos": [
        st.Page(risk.render, title="Volatilidade e risco", icon=":material/ssid_chart:", url_path="risco"),
        st.Page(cycles.render, title="Ciclos de mercado", icon=":material/cycle:", url_path="ciclos"),
        st.Page(comparisons.render, title="Comparação histórica", icon=":material/compare_arrows:", url_path="comparacao"),
    ],
    "Ativos": [
        st.Page(assets.render, title="Análise de ativos", icon=":material/candlestick_chart:", url_path="ativos"),
    ],
    "Documentação": [
        st.Page(methodology.render, title="Metodologia e dados", icon=":material/menu_book:", url_path="metodologia"),
    ],
}
nav = st.navigation(pages)

st.session_state["gf"] = global_filters(ibov.index.min().date(), ibov.index.max().date())
nav.run()
