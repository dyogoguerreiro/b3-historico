"""Dashboard 5 — Ciclos de mercado."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from analysis import market_cycles as mc
from components import charts
from components import formatting as fmt
from components.cards import KPI, info_card, kpi_row, note, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx, meta


@st.cache_data(show_spinner=False, ttl=6 * 3600)
def _phases(s: pd.Series, threshold: float):
    bb = mc.bull_bear_phases(s, threshold)
    rec = mc.recovery_phases(s, bb)
    cons = mc.consolidation_phases(s)
    hv, thr = mc.high_vol_phases(s)
    return bb, rec, cons, hv, thr


def render() -> None:
    c = ctx()
    s = c.s
    page_header("Ciclos de mercado", "Bull e bear markets, recuperações, consolidações e períodos de alta volatilidade com critérios explícitos.", meta(c))
    threshold = st.select_slider("Limiar da regra bull/bear", options=[0.15, 0.20, 0.25, 0.30], value=0.20, format_func=lambda v: f"{int(v * 100)}%",
                                 key="cy_thr", help="Movimento mínimo, a partir de um topo/fundo, para confirmar a virada de ciclo. Convenção de mercado: 20%.")
    bb, rec, cons, hv, thr = _phases(s, threshold)
    cur = bb.iloc[-1]
    bulls, bears = bb[bb["fase"] == "Bull"], bb[bb["fase"] == "Bear"]

    kpi_row([
        KPI("Fase atual", cur["fase"], cur["retorno"], context=("em curso desde " if cur["em_andamento"] else "desde ") + fmt.dt(cur["inicio"]),
            badge_tone="pos" if cur["fase"] == "Bull" else "neg"),
        KPI("Duração da fase atual", fmt.months(cur["pregoes"]), delta_text=f"{int(cur['pregoes'])} pregões", badge_tone="neu", context="", small=True),
        KPI("Bulls · Bears", f"{len(bulls)} · {len(bears)}", delta_text=f"limiar {int(threshold * 100)}%", badge_tone="acc", context="no período"),
        KPI("Bull médio", fmt.pct(bulls["retorno"].median(), 0, True), delta_text=fmt.months(bulls["pregoes"].median()), badge_tone="pos", context="mediana de retorno · duração"),
        KPI("Bear médio", fmt.pct(bears["retorno"].median(), 0, True), delta_text=fmt.months(bears["pregoes"].median()), badge_tone="neg", context="mediana de retorno · duração"),
    ])

    layers = st.pills("Camadas", ["Bull", "Bear", "Recuperação", "Consolidação", "Alta volatilidade"], selection_mode="multi",
                      default=["Bull", "Bear", "Consolidação"], key="cy_layers")
    with card("main"):
        fig = charts.line_chart({c.serie: s}, f"{c.label} — ciclos de mercado",
                                "Escala logarítmica · faixas: verde = bull, vermelho = bear, azul = consolidação, ciano = recuperação, âmbar = alta volatilidade",
                                log=True, height=470)
        bands = pd.concat([bb[bb["fase"].isin(layers)], rec if "Recuperação" in layers else None, cons if "Consolidação" in layers else None,
                           hv if "Alta volatilidade" in layers else None], ignore_index=True)
        if not bands.empty:
            charts.add_bands(fig, bands)
            charts.legend_patches(fig, [x for x in ["Bull", "Bear", "Recuperação", "Consolidação", "Alta volatilidade"] if x in layers])
        plot(fig, "cy_main")

    left, right = two_cols((3, 2))
    allph = pd.concat([bb, rec, cons, hv.assign(retorno=np.nan)], ignore_index=True)
    with left, card("gantt"):
        plot(charts.phase_timeline(allph, "Linha do tempo dos ciclos", "Cada barra é uma fase; passe o mouse para ver datas, duração e retorno", 330), "cy_gantt")
    with right, card("stats"):
        section_title("Comparativo por tipo de fase", "")
        g = bb.groupby("fase").agg(fases=("fase", "size"), retorno_mediano=("retorno", "median"), pregoes_medio=("pregoes", "mean"),
                                   vol_mediana=("vol_anual", "median")).reset_index()
        if not rec.empty:
            g = pd.concat([g, pd.DataFrame([{"fase": "Recuperação", "fases": len(rec), "retorno_mediano": rec["retorno"].median(),
                                              "pregoes_medio": rec["pregoes"].mean(), "vol_mediana": np.nan}])])
        if not cons.empty:
            g = pd.concat([g, pd.DataFrame([{"fase": "Consolidação", "fases": len(cons), "retorno_mediano": np.nan,
                                              "pregoes_medio": cons["pregoes"].mean(), "vol_mediana": np.nan}])])
        g = g.astype({"retorno_mediano": float, "vol_mediana": float, "pregoes_medio": float})
        g["retorno_mediano"] *= 100
        g["vol_mediana"] *= 100
        st.dataframe(g, hide_index=True, width="stretch", column_config={
            "fase": "Fase", "fases": st.column_config.NumberColumn("Nº", format="%d"),
            "retorno_mediano": st.column_config.NumberColumn("Retorno mediano (%)", format="%+.1f"),
            "pregoes_medio": st.column_config.NumberColumn("Duração média (pregões)", format="%.0f"),
            "vol_mediana": st.column_config.NumberColumn("Vol. mediana (%)", format="%.1f"),
        })
        note(f"<b>Alta volatilidade:</b> vol. de 63 pregões acima de {fmt.pct(thr, 1)} (percentil 90 da série no período).")

    section_title("Todas as fases bull/bear", "")
    show = bb.assign(retorno=bb["retorno"] * 100, vol_anual=bb["vol_anual"] * 100)
    st.dataframe(show, hide_index=True, width="stretch", height=380, column_config={
        "fase": "Fase", "inicio": st.column_config.DateColumn("Início", format="DD/MM/YYYY"), "fim": st.column_config.DateColumn("Fim", format="DD/MM/YYYY"),
        "pregoes": st.column_config.NumberColumn("Pregões", format="%d"),
        "retorno": st.column_config.NumberColumn("Retorno (%)", format="%+.1f"),
        "vol_anual": st.column_config.NumberColumn("Vol. anual (%)", format="%.1f"),
        "em_andamento": st.column_config.CheckboxColumn("Em curso"),
    })
    download_csv(bb, f"ciclos_{c.serie}.csv")

    with st.expander("Critérios de classificação e conferência por agrupamento (K-Means)"):
        info_card("Regras", "<ul>"
                  f"<li><b>Bear</b>: do topo até o fundo seguinte com queda ≥ {int(threshold * 100)}%. <b>Bull</b>: do fundo até o topo seguinte com alta ≥ {int(threshold * 100)}% "
                  "(datação de topos e fundos — Pagan &amp; Sossounov, 2003, simplificada). A última fase só é confirmada após um novo movimento do limiar.</li>"
                  "<li><b>Recuperação</b>: do fundo de um bear até o índice voltar ao topo que o originou.</li>"
                  "<li><b>Consolidação</b>: janelas de 126 pregões com amplitude &lt; 15% e retorno entre −10% e +10% (janelas sobrepostas são unidas; "
                  "pode ocorrer dentro de um bull).</li>"
                  "<li><b>Alta volatilidade</b>: volatilidade de 63 pregões acima do percentil 90.</li></ul>")
        km = mc.kmeans_regimes(s)
        share = km["regime"].value_counts(normalize=True)
        fig = charts.line_chart({c.serie: s}, "Regimes por K-Means (k = 3)", "Agrupamento não supervisionado em retorno e volatilidade de 63 pregões — só para conferência das regras",
                                log=True, height=360)
        colors = {"Alta": "rgba(16,185,129,0.10)", "Lateral/Baixa": "rgba(148,163,184,0.08)", "Estresse (alta vol.)": "rgba(239,68,68,0.14)"}
        lab = km["regime"]
        grp = (lab != lab.shift()).cumsum()
        segs = pd.DataFrame([{"fase": v.iloc[0], "inicio": v.index[0], "fim": v.index[-1]} for _, v in lab.groupby(grp)])
        charts.add_bands(fig, segs, colors=colors)
        plot(fig, "cy_km")
        st.caption(" · ".join(f"{k}: {fmt.pct(v, 0)} dos dias" for k, v in share.items()))
    footer(SOURCES, c.updated)
