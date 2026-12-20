"""Dashboard — Sinais dos agentes e carteira simulada (trader/agentes.py)."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from components import charts, data
from components import formatting as fmt
from components.cards import KPI, esc, info_card, kpi_row, note, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols

FONTES = "banco Trader (COTAHIST B3, CVM, Banco Central, notícias) · agentes de análise em modo simulado"
CFG = {
    "acao": st.column_config.TextColumn("Ação"), "ticker": st.column_config.TextColumn("Ativo"),
    "preco_ref": st.column_config.NumberColumn("Preço ref.", format="%.2f"), "stop": st.column_config.NumberColumn("Stop", format="%.2f"),
    "alvo": st.column_config.NumberColumn("Alvo", format="%.2f"), "quantidade": st.column_config.NumberColumn("Qtd.", format="%d"),
    "nota": st.column_config.ProgressColumn("Nota", format="%.0f", min_value=0, max_value=100),
    "nota_tecnico": st.column_config.NumberColumn("Técnico", format="%.0f"),
    "nota_fundamentos": st.column_config.NumberColumn("Fundam.", format="%.0f"),
    "nota_noticias": st.column_config.NumberColumn("Notícias", format="%.0f"),
    "motivos": st.column_config.TextColumn("Motivos", width="large"), "status": st.column_config.TextColumn("Situação"),
}


def _motivos(m) -> str:
    try:
        return " · ".join(json.loads(m)) if isinstance(m, str) else ""
    except ValueError:
        return str(m)


def render() -> None:
    s = data.table("fato_sinal")
    p = data.table("fato_patrimonio_agentes")
    page_header("Agentes: sinais do dia", "Mercado, técnico, fundamentos, notícias e risco combinados. Carteira SIMULADA: nenhuma ordem real é enviada.",
                {"Modo": "simulado"})
    if s.empty:
        note("Os agentes ainda não geraram sinais no banco do app.")
        return
    dia = s["data"].max()
    hoje = s[s["data"] == dia].copy()
    hoje["motivos"] = hoje["motivos"].apply(_motivos)
    regime = hoje["regime"].dropna().iloc[0] if hoje["regime"].notna().any() else "—"
    tot = p.sort_values("data")["total"] if len(p) else pd.Series(dtype=float)
    kpi_row([
        KPI("Pregão analisado", fmt.dt(dia), delta_text=regime, badge_tone={"ATAQUE": "pos", "NEUTRO": "warn", "DEFESA": "neg"}.get(regime, "neu"),
            context="regime de mercado", small=True),
        KPI("Comprar", str(int((hoje.acao == "COMPRAR").sum())), delta_text="executa na abertura seguinte", badge_tone="pos", context="", small=True),
        KPI("Vender", str(int((hoje.acao == "VENDER").sum())), delta_text="stop, alvo, tempo ou regime", badge_tone="neg", context="", small=True),
        KPI("Patrimônio simulado", fmt.brl(tot.iloc[-1], 0) if len(tot) else "—",
            tot.iloc[-1] / tot.iloc[0] - 1 if len(tot) > 1 else None, context="desde o início", small=True),
    ])
    left, right = two_cols((2, 1))
    with left, card("sinais"):
        section_title("Ordens do dia", "COMPRAR/VENDER vão para a carteira simulada; OBSERVAR é lista de espera")
        cols = ["acao", "ticker", "preco_ref", "stop", "alvo", "quantidade", "nota", "nota_tecnico", "nota_fundamentos", "nota_noticias", "motivos", "status"]
        ordem = hoje.assign(_o=hoje["acao"].map({"VENDER": 0, "COMPRAR": 1, "OBSERVAR": 2})).sort_values(["_o", "nota"], ascending=[True, False])
        st.dataframe(ordem[cols], hide_index=True, width="stretch", height=430, column_config=CFG)
        download_csv(ordem[cols], f"sinais_{dia:%Y%m%d}.csv")
    with right:
        with card("curva"):
            section_title("Carteira simulada", "patrimônio diário (caixa rende Selic)")
            if len(p) > 1:
                plot(charts.line_chart({"Patrimônio": p.set_index("data")["total"].astype(float)}, "", height=300, yfmt=",.0f"), key="pat")
            else:
                note("A curva aparece a partir do segundo pregão simulado.")
        info_card("Como os agentes decidem", "<ul>"
                  "<li><b>Mercado</b>: regime e teto de exposição; em DEFESA não há compras novas.</li>"
                  "<li><b>Técnico</b> (50%): força relativa, baixa volatilidade, tendência MM50/MM200 e distância da máxima.</li>"
                  "<li><b>Fundamentos</b> (30%): tela boas e baratas (qualidade + preço).</li>"
                  "<li><b>Notícias</b> (20%): tom das notícias da ação; cenário macro negativo reduz o teto.</li>"
                  "<li><b>Risco</b>: stop em 2 ATR, alvo 2R, 1% do patrimônio em risco por operação, máx. 10 posições.</li></ul>")
    hist = s[s["acao"] != "OBSERVAR"].sort_values("data", ascending=False).copy()
    if len(hist):
        with card("hist"):
            section_title("Histórico de ordens", "últimos 180 dias")
            hist["motivos"] = hist["motivos"].apply(_motivos)
            st.dataframe(hist[["data"] + cols], hide_index=True, width="stretch", height=300,
                         column_config=CFG | {"data": st.column_config.DateColumn("Data", format="DD/MM/YYYY")})
    note(f"{esc('Simulação educacional: decisões no fechamento, execução na abertura do pregão seguinte, com custos. Não é recomendação de investimento.')}")
    footer(FONTES, data.last_update())
