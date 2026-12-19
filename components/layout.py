"""Helpers de layout: CSS global, containers em card, grid de 2 colunas, gráficos e rodapé."""
from __future__ import annotations

import itertools

import pandas as pd
import streamlit as st

from components import formatting as fmt
from components.charts import CONFIG
from components.theme import load_css

_counter = itertools.count()


def inject_css() -> None:
    st.markdown(f"<style>{load_css()}</style>", unsafe_allow_html=True)


def card(key: str | None = None):
    """Container com aparência de card (estilizado via classe st-key-card*)."""
    return st.container(border=False, key=f"card_{key or next(_counter)}")


def two_cols(ratio=(1, 1)):
    return st.columns(ratio, gap="medium")


def plot(fig, key: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", config=CONFIG, key=key, theme=None)


def download_csv(df: pd.DataFrame, filename: str, label: str = "Baixar CSV") -> None:
    csv = df.to_csv(index=False, sep=";", decimal=",", date_format="%d/%m/%Y").encode("utf-8-sig")
    st.download_button(f"⤓  {label}", data=csv, file_name=filename, mime="text/csv", key=f"dl_{filename}")


def footer(sources: str, updated: str) -> None:
    st.markdown(
        f'<div class="footer"><span>Fontes: {fmt_html(sources)}</span>'
        f'<span class="mono">Última carga: {fmt_html(updated)} · Projeto acadêmico — não é recomendação de investimento</span></div>',
        unsafe_allow_html=True,
    )


def fmt_html(text: str) -> str:
    import html

    return html.escape(text)


def period_label(start, end) -> str:
    return f"{fmt.dt(start)} → {fmt.dt(end)}"
