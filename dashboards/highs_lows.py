"""Dashboard 2 — Altas e baixas históricas."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import drawdown_analysis as dda
from analysis import returns_analysis as ra
from components import charts
from components import formatting as fmt
from components.cards import KPI, kpi_row, note, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx, meta

HORIZONS = {"Diário": ("D", None), "Mensal": ("ME", None), "Anual": ("YE", None), "Janela de 12 meses": ("W", 252)}


def render() -> None:
    c = ctx()
    s = c.s
    page_header("Altas e baixas históricas", "Maiores valorizações e quedas, sequências, correções e tempo de recuperação.", meta(c))

    years = ra.annual_table(s)
    full_years = years[~years["parcial"]] if (~years["parcial"]).any() else years
    best_y = full_years.loc[full_years["retorno"].idxmax()]
    worst_y = full_years.loc[full_years["retorno"].idxmin()]
    daily = ra.daily_returns(s)
    up = ra.longest_streak(daily, "alta")
    down = ra.longest_streak(daily, "baixa")
    monthly = ra.period_returns(s, "ME")
    up_m = ra.longest_streak(monthly, "alta")

    kpi_row([
        KPI("Maior alta anual", fmt.pct(best_y["retorno"], 1, True), best_y["retorno"], delta_text=str(int(best_y["ano"])), context="ano completo"),
        KPI("Maior queda anual", fmt.pct(worst_y["retorno"], 1, True), worst_y["retorno"], delta_text=str(int(worst_y["ano"])), context="ano completo"),
        KPI("Maior sequência de alta", f"{up['periodos']} pregões" if up is not None else "—", delta_text=fmt.pct(up["retorno"], 1, True) if up is not None else None,
            badge_tone="pos", context=f"{fmt.dt(up['inicio'])} → {fmt.dt(up['fim'])}" if up is not None else "", small=True),
        KPI("Maior sequência de baixa", f"{down['periodos']} pregões" if down is not None else "—", delta_text=fmt.pct(down["retorno"], 1, True) if down is not None else None,
            badge_tone="neg", context=f"{fmt.dt(down['inicio'])} → {fmt.dt(down['fim'])}" if down is not None else "", small=True),
        KPI("Meses seguidos em alta", f"{up_m['periodos']} meses" if up_m is not None else "—", delta_text=fmt.pct(up_m["retorno"], 1, True) if up_m is not None else None,
            badge_tone="pos", context=f"desde {up_m['inicio']:%m/%Y}" if up_m is not None else "", small=True),
    ])

    # ---------------- Heatmap
    with card("heat"):
        mat = ra.monthly_matrix(s)
        plot(charts.returns_heatmap(mat, "Mapa de retornos mensais",
                                    "Linhas = anos, colunas = meses + total anual · escala divergente vermelho–cinza–verde (cores saturam em ±percentil 97)"),
             "hl_heat")

    # ---------------- Rankings
    section_title("Rankings", "escolha o horizonte; janelas de 12 meses não se sobrepõem")
    horizon = st.segmented_control("Horizonte", list(HORIZONS), default="Mensal", key="hl_h", label_visibility="collapsed") or "Mensal"
    freq, win = HORIZONS[horizon]
    if win:
        best = ra.rolling_window_extremes(s, win, 10, True)
        worst = ra.rolling_window_extremes(s, win, 10, False)
        lab_b = best["inicio"].dt.strftime("%m/%Y") + " → " + best["fim"].dt.strftime("%m/%Y")
        lab_w = worst["inicio"].dt.strftime("%m/%Y") + " → " + worst["fim"].dt.strftime("%m/%Y")
        vb, vw = best["retorno"], worst["retorno"]
    else:
        r = daily if freq == "D" else ra.period_returns(s, freq)
        if freq == "YE":
            r = years.set_index(pd.to_datetime(years["ano"].astype(str) + "-12-31"))["retorno"]
        b, w = ra.rank_periods(r, 10, True), ra.rank_periods(r, 10, False)
        f = {"D": "%d/%m/%Y", "ME": "%m/%Y", "YE": "%Y"}[freq]
        lab_b, lab_w, vb, vw = b.index.strftime(f), w.index.strftime(f), b.values, w.values
    tf = lambda v: f"{v * 100:+.1f}%".replace(".", ",")  # noqa: E731
    left, right = two_cols()
    with left, card("best"):
        plot(charts.ranking_bars(lab_b, vb, f"Maiores altas · {horizon.lower()}", "Top 10 do período selecionado", True, 400, tf), "hl_best")
    with right, card("worst"):
        plot(charts.ranking_bars(lab_w, vw, f"Maiores quedas · {horizon.lower()}", "Top 10 do período selecionado", False, 400, tf), "hl_worst")

    # ---------------- Drawdowns
    section_title("Correções e quedas a partir de topos", "episódios com queda ≥ 10% desde o último topo e tempo até recuperar o topo")
    note("<b>Critério:</b> recuo &lt; 10%; <b>correção</b> = 10% a 20%; <b>bear market</b> ≥ 20% (convenção de mercado). "
         "Recuperação = primeiro pregão em que o índice volta ao nível do topo anterior.")
    ep = dda.drawdown_episodes(s, 0.10).sort_values("profundidade")
    counts = ep["tipo"].value_counts()
    cc1, cc2, cc3 = st.columns(3)
    cc1.metric("Correções (10–20%)", int(counts.get("Correção (10–20%)", 0)))
    cc2.metric("Bear markets (≥ 20%)", int(counts.get("Bear market (≥20%)", 0)))
    med = ep.loc[ep["recuperado"], "pregoes_total"].median()
    cc3.metric("Duração mediana topo → recuperação", fmt.months(med))
    show = ep.assign(profundidade=ep["profundidade"] * 100)
    st.dataframe(
        show[["tipo", "topo", "fundo", "recuperacao", "profundidade", "pregoes_ate_fundo", "pregoes_recuperacao", "dias_corridos_total"]],
        hide_index=True, width="stretch", height=360,
        column_config={
            "tipo": "Tipo",
            "topo": st.column_config.DateColumn("Topo", format="DD/MM/YYYY"),
            "fundo": st.column_config.DateColumn("Fundo", format="DD/MM/YYYY"),
            "recuperacao": st.column_config.DateColumn("Recuperação", format="DD/MM/YYYY", help="Vazio = ainda não recuperado"),
            "profundidade": st.column_config.ProgressColumn("Queda máxima (%)", format="%.1f%%", min_value=-70, max_value=0),
            "pregoes_ate_fundo": st.column_config.NumberColumn("Pregões até o fundo", format="%d"),
            "pregoes_recuperacao": st.column_config.NumberColumn("Pregões para recuperar", format="%d"),
            "dias_corridos_total": st.column_config.NumberColumn("Dias corridos (total)", format="%d"),
        },
    )
    download_csv(ep, f"episodios_queda_{c.serie}.csv")
    footer(SOURCES, c.updated)
