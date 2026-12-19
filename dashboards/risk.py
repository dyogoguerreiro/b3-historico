"""Dashboard 4 — Volatilidade e risco."""
from __future__ import annotations

import streamlit as st

from analysis import drawdown_analysis as dda
from analysis import market_cycles as mc
from analysis import volatility_analysis as va
from components import charts
from components import formatting as fmt
from components.cards import KPI, info_card, kpi_row, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx, meta


def render() -> None:
    c = ctx()
    s = c.s
    r = s.pct_change().dropna()
    rs = va.risk_summary(s, c.cdi)
    page_header("Volatilidade e risco", "Quanto o índice oscila, quão fundo cai e como os retornos se distribuem.", meta(c))

    kpi_row([
        KPI("Volatilidade anualizada", fmt.pct(rs["vol_anual"], 1), delta_text=f"diária {fmt.pct(rs['vol_diaria'], 2)}", badge_tone="neu", context="σ × √252"),
        KPI("Max Drawdown", fmt.pct(rs["max_drawdown"], 1), rs["max_drawdown"], delta_text=fmt.dt(dda.drawdown(s).idxmin()), context="data do fundo"),
        KPI("Sharpe (CDI)", fmt.num(rs["sharpe"], 2), delta_text=f"Sortino {fmt.num(rs['sortino'], 2)}", badge_tone="pos" if rs["sharpe"] > 0 else "neg",
            context="excesso sobre o CDI"),
        KPI("Assimetria / Curtose", f"{fmt.num(rs['assimetria'], 2)} / {fmt.num(rs['curtose_excesso'], 1)}", delta_text="caudas pesadas" if rs["curtose_excesso"] > 1 else "≈ normal",
            badge_tone="warn" if rs["curtose_excesso"] > 1 else "neu", context="curtose em excesso", small=True),
        KPI("VaR 95% (1 dia)", fmt.pct(rs["var95"], 2), delta_text=f"CVaR {fmt.pct(rs['cvar95'], 2)}", badge_tone="neg", context="histórico"),
    ])

    with card("volstack"):
        vol = va.rolling_vol(r, (30, 90, 252))
        fig = charts.vol_underwater(vol, dda.drawdown(s), "Volatilidade móvel e drawdown",
                                    "Acima: volatilidade anualizada em janelas de 30, 90 e 252 pregões · Abaixo: distância do topo (underwater) — eixo X sincronizado")
        plot(fig, "rk_stack")

    left, right = two_cols()
    with left, card("hist"):
        plot(charts.histogram_kde(r, rs["var95"], rs["var99"], "Distribuição dos retornos diários",
                                  "Histograma + densidade (KDE) vs. normal · linhas: média e VaR histórico 95%/99%"), "rk_hist")
    with right, card("decades"):
        grp = st.segmented_control("Agrupar por", ["Década", "Ciclo bull/bear"], default="Década", key="rk_grp") or "Década"
        if grp == "Década":
            labels = va.decade_labels(s.index)
        else:
            ph = mc.bull_bear_phases(s)
            import pandas as pd

            labels = pd.Series(index=s.index, dtype=object)
            for _, x in ph.iterrows():
                labels.loc[x["inicio"]: x["fim"]] = f"{x['fase']} {x['inicio']:%m/%Y}"
        tbl = va.risk_by_group(s, labels, c.cdi)
        tbl = tbl.sort_values("inicio")
        show = tbl.copy()
        for col in ("retorno", "vol_anual", "max_drawdown", "var95"):
            show[col] = show[col] * 100
        st.dataframe(show[["grupo", "pregoes", "retorno", "vol_anual", "max_drawdown", "sharpe", "var95", "assimetria", "curtose_excesso"]],
                     hide_index=True, width="stretch", column_config={
                         "grupo": "Período", "pregoes": st.column_config.NumberColumn("Pregões", format="%d"),
                         "retorno": st.column_config.NumberColumn("Retorno (%)", format="%+.1f"),
                         "vol_anual": st.column_config.ProgressColumn("Vol. anual (%)", format="%.1f", min_value=0, max_value=80),
                         "max_drawdown": st.column_config.NumberColumn("MDD (%)", format="%.1f"),
                         "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f"),
                         "var95": st.column_config.NumberColumn("VaR 95% (%)", format="%.2f"),
                         "assimetria": st.column_config.NumberColumn("Assim.", format="%.2f"),
                         "curtose_excesso": st.column_config.NumberColumn("Curtose", format="%.1f"),
                     })
        download_csv(tbl, f"risco_por_{grp.lower().replace(' ', '_').replace('/', '_')}_{c.serie}.csv")

    section_title("Como interpretar", "")
    a, b, d = st.columns(3)
    with a:
        info_card("Volatilidade e drawdown",
                  "<p><b>Volatilidade</b> é o desvio-padrão dos retornos, anualizado por √252. Mede o tamanho típico das oscilações, "
                  "não a direção. <b>Drawdown</b> é a distância do último topo; o <b>Max Drawdown</b> é a pior perda que um investidor que "
                  "comprou no topo teria sofrido no período.</p>")
    with b:
        info_card("Sharpe e Sortino",
                  "<p><b>Sharpe</b> = retorno médio acima do CDI ÷ desvio-padrão desse excesso, anualizado. Valores perto de zero indicam que o "
                  "índice pagou pouco acima da renda fixa pelo risco assumido. <b>Sortino</b> usa só a volatilidade das quedas.</p>")
    with d:
        jb = "rejeita" if rs["jb_pvalor"] < 0.05 else "não rejeita"
        info_card("Assimetria, curtose e VaR",
                  f"<p>Curtose em excesso de <b>{fmt.num(rs['curtose_excesso'], 1)}</b> indica caudas mais pesadas que a normal: dias extremos são mais "
                  f"frequentes do que um modelo gaussiano prevê. O teste de Jarque-Bera <b>{jb}</b> a normalidade (p = {fmt.num(rs['jb_pvalor'], 3)}). "
                  f"<b>VaR 95%</b> histórico: em 95% dos dias a perda não passou de {fmt.pct(abs(rs['var95']), 2)}; o CVaR é a perda média nos 5% piores dias.</p>")
    footer(SOURCES, c.updated)
