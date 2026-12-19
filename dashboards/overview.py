"""Dashboard 1 — Visão geral do mercado."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import market_analysis as ma
from analysis import returns_analysis as ra
from analysis.drawdown_analysis import drawdown
from components import charts, data
from components import formatting as fmt
from components.cards import KPI, esc, kpi_row, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx, meta

ZOOM = {"1A": 1, "5A": 5, "10A": 10, "Período": None}


def _executive_summary(s: pd.Series, fs: dict, years: pd.DataFrame, label: str) -> str:
    full = years[~years["parcial"]]
    pos = int((full["retorno"] > 0).sum())
    dd_now = float(drawdown(s).iloc[-1])
    parts = [
        f"No período de <b>{fmt.dt(fs['inicio'])}</b> a <b>{fmt.dt(fs['fim'])}</b>, o {esc(label)} acumulou "
        f"<span class='{fmt.tone(fs['retorno_total'])}'>{fmt.pct(fs['retorno_total'], 1, True)}</span>, "
        f"equivalente a <b>{fmt.pct(fs['cagr'], 1)}</b> ao ano (CAGR).",
        f"A volatilidade anualizada foi de <b>{fmt.pct(fs['vol_anual'], 1)}</b> e a maior queda desde um topo (Max Drawdown) "
        f"chegou a <span class='neg'>{fmt.pct(fs['max_drawdown'], 1)}</span>.",
    ]
    if len(full):
        parts.append(
            f"Dos {len(full)} anos completos, <b>{pos}</b> terminaram positivos. O melhor foi <b>{fs['melhor_ano']}</b> "
            f"(<span class='pos'>{fmt.pct(fs['melhor_ano_ret'], 1, True)}</span>) e o pior, <b>{fs['pior_ano']}</b> "
            f"(<span class='neg'>{fmt.pct(fs['pior_ano_ret'], 1, True)}</span>)."
        )
    parts.append(
        f"O Sharpe contra o CDI foi de <b>{fmt.num(fs['sharpe'], 2)}</b>: "
        + ("o índice remunerou o risco acima do CDI." if fs["sharpe"] > 0 else "o índice <b>não</b> superou o CDI ajustado ao risco no período.")
    )
    parts.append(f"No último pregão, o índice estava <b>{fmt.pct(abs(dd_now), 1)}</b> abaixo do seu topo no período." if dd_now < -0.001 else "No último pregão, o índice estava no topo do período.")
    return "<div class='summary'>" + "<br><br>".join(parts) + "</div>"


def render() -> None:
    c = ctx()
    s, full = c.s, c.full
    fs = ma.fact_sheet(s, c.cdi)
    years = ra.annual_table(s)
    page_header("Visão geral do mercado", f"Evolução histórica do {c.label}, retornos e resumo do período selecionado.", meta(c))

    # ---------------- KPIs
    last = s.iloc[-1]
    y1 = s.loc[s.index[-1] - pd.DateOffset(years=1):]
    ath = full.loc[: s.index[-1]].max()
    kpi_row([
        KPI("Último fechamento", fmt.pts(last) if c.serie in ("IBOV",) else fmt.num(last, 2), ra.total_return(y1), context="em 12 meses", spark=y1),
        KPI("Retorno no período", fmt.pct(fs["retorno_total"], 0, True), fs["retorno_total"], delta_text=f"{fmt.dt(fs['inicio'])}", context="desde",
            spark=s, badge_tone="neu"),
        KPI("CAGR", fmt.pct(fs["cagr"], 1), delta_text=f"CDI {fmt.pct(ma.cagr_cdi(c.cdi, s.index), 1)} a.a.", context="vs. CDI",
            badge_tone="pos" if fs["cagr"] > ma.cagr_cdi(c.cdi, s.index) else "neg"),
        KPI("Volatilidade anualizada", fmt.pct(fs["vol_anual"], 1), delta_text=f"Sharpe {fmt.num(fs['sharpe'], 2)}", context="σ × √252",
            badge_tone="neu"),
        KPI("Máximo histórico", fmt.pts(ath) if c.serie == "IBOV" else fmt.num(ath, 2), last / ath - 1, context=f"em {fmt.dt(full.loc[: s.index[-1]].idxmax())}",
            invert=False),
    ])

    # ---------------- Hero chart
    with card("hero"):
        h1, h2 = st.columns([3, 2])
        with h1:
            view = st.segmented_control("Exibir", ["Pontos", "Retorno acumulado", "Real (IPCA)"], default="Pontos", key="ov_view",
                                        label_visibility="collapsed")
        with h2:
            zoom = st.segmented_control("Zoom", list(ZOOM), default="Período", key="ov_zoom", label_visibility="collapsed")
        yrs = ZOOM.get(zoom or "Período")
        z = s if yrs is None else s.loc[s.index[-1] - pd.DateOffset(years=yrs):]
        if view == "Retorno acumulado":
            fig = charts.line_chart({c.serie: ra.cumulative_return(z)}, f"Retorno acumulado — {c.label}",
                                    f"Quanto o índice rendeu desde {fmt.dt(z.index[0])} (sem dividendos)", yfmt=".0%", height=440)
        elif view == "Real (IPCA)":
            mm = data.macro_monthly().set_index("mes")["ipca_mes"].dropna()
            real = ma.real_index(z, mm)
            fig = charts.line_chart({f"{c.serie} nominal": z, f"{c.serie} real (IPCA)": real}, f"{c.label}: nominal × real",
                                    "Série deflacionada pelo IPCA, em pontos de hoje — quanto da alta foi só inflação",
                                    log=c.f.log_scale, height=440,
                                    colors={f"{c.serie} nominal": "#3B82F6", f"{c.serie} real (IPCA)": "#F59E0B"})
        else:
            fig = charts.line_chart({c.serie: z}, f"{c.label} — série histórica",
                                    f"Fechamento diário · escala {'logarítmica (variações % comparáveis)' if c.f.log_scale else 'linear'}",
                                    log=c.f.log_scale, height=440)
        plot(fig, "ov_hero")

    # ---------------- Grid 2 colunas
    left, right = two_cols((3, 2))
    with left, card("years"):
        plot(charts.diverging_bars(years["ano"].astype(str), years["retorno"], "Retorno por ano",
                                   "Verde = alta, vermelho = queda · anos parciais incluídos (início/fim do recorte)",
                                   height=400, text_fmt=lambda v: f"{v * 100:+.0f}%".replace(".", ",")), "ov_years")
    with right, card("summary"):
        section_title("Resumo executivo", "gerado a partir dos números do período")
        st.markdown(_executive_summary(s, fs, years, c.label), unsafe_allow_html=True)

    # ---------------- Tabela
    section_title("Retornos anuais e mercado", "volume e quantidade de ativos negociados vêm do banco Trader (ações + FII à vista)")
    mkt = data.table("fato_mercado_diario")
    mkt = mkt[(mkt["data"] >= s.index.min()) & (mkt["data"] <= s.index.max())]
    by_year = mkt.groupby(mkt["data"].dt.year).agg(volume=("volume", "sum"), ativos=("ativos_negociados", "max"))
    tbl = years.merge(by_year, left_on="ano", right_index=True, how="left")
    tbl["fechamento"] = s.resample("YE").last().dropna().values[: len(tbl)]
    tbl = tbl[["ano", "fechamento", "retorno", "volume", "ativos", "parcial"]].sort_values("ano", ascending=False)
    st.dataframe(
        tbl.assign(retorno=tbl["retorno"] * 100, volume=tbl["volume"] / 1e9),
        hide_index=True,
        width="stretch",
        column_config={
            "ano": st.column_config.NumberColumn("Ano", format="%d"),
            "fechamento": st.column_config.NumberColumn("Fechamento", format="localized"),
            "retorno": st.column_config.ProgressColumn("Retorno no ano (%)", format="%+.1f%%", min_value=-60, max_value=160),
            "volume": st.column_config.NumberColumn("Volume (R$ bi)", format="%.1f"),
            "ativos": st.column_config.NumberColumn("Ativos negociados (máx/dia)", format="%d"),
            "parcial": st.column_config.CheckboxColumn("Ano parcial"),
        },
        height=320,
    )
    download_csv(tbl, f"retornos_anuais_{c.serie}.csv")
    footer(SOURCES, c.updated)
