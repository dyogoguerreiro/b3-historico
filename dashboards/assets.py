"""Dashboard 7 — Análise de ativos (ações e FII líquidos)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import assets_analysis as aa
from components import charts, data
from components import formatting as fmt
from components.cards import KPI, kpi_row, note, page_header, section_title
from components.filters import section
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx

DEFAULT = ["PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3", "WEGE3"]


@st.cache_data(show_spinner=False, ttl=6 * 3600)
def _metrics(start, end) -> pd.DataFrame:
    monthly = data.table("fato_retorno_mensal")
    cdi_m = data.macro_monthly().set_index("mes")["cdi_mes"]
    return aa.monthly_metrics(monthly, start, end, cdi_m)


def render() -> None:
    c = ctx()
    a0, a1 = c.f.ts
    dim = data.assets()
    universe = dim[dim["no_universo"]]
    daily_ok = set(dim.loc[dim["serie_diaria"], "ticker"])

    # ---------------- filtros (sidebar)
    section("Ativos")
    tipos = st.sidebar.multiselect("Tipo", ["Ação", "FII"], default=["Ação"], key="as_tipo")
    setores = sorted(universe["setor"].unique())
    setor_sel = st.sidebar.multiselect("Setor", setores, key="as_setor", placeholder="Todos os setores")
    pool = universe[universe["tipo"].isin(tipos or ["Ação", "FII"])]
    if setor_sel:
        pool = pool[pool["setor"].isin(setor_sel)]
    options = sorted(set(pool["ticker"]) & daily_ok)
    default = [t for t in DEFAULT if t in options] or options[:5]
    sel = st.sidebar.multiselect("Ativos para comparar (até 12)", options, default=default, max_selections=12, key="as_sel")

    page_header("Análise de ativos", "Desempenho, risco e correlação das ações e FII líquidos do banco Trader.",
                {"Universo": f"{len(universe)} ativos líquidos", "Período": f"{a0:%d/%m/%Y} → {a1:%d/%m/%Y}"})
    note("<b>Método:</b> retornos de <b>preço</b> ajustados por desdobramentos e grupamentos — dividendos e JCP não incluídos (limitação do banco). "
         "Rankings usam retornos mensais na janela própria de cada ativo (mín. 12 meses, cobertura ≥ 90%); comparações usam só a janela comum.")

    min_m = st.sidebar.select_slider("Histórico mínimo no ranking", options=[12, 24, 36, 60, 120], value=36, key="as_minm",
                                     format_func=lambda m: f"{m} meses", help="Evita que papéis negociados por pouco tempo dominem o ranking.")
    met = _metrics(a0, a1)
    met = met[met["meses"] >= min_m]
    met = met.merge(dim[["ticker", "nome_empresarial", "setor", "tipo"]], on="ticker", how="left")
    met = met[met["ticker"].isin(pool["ticker"]) & met["valido"]]
    if met.empty:
        st.info("Nenhum ativo atende aos critérios com os filtros atuais.")
        st.stop()
    best, worst = met.loc[met["cagr"].idxmax()], met.loc[met["cagr"].idxmin()]
    top_sh = met.dropna(subset=["sharpe"]).sort_values("sharpe").iloc[-1]
    kpi_row([
        KPI("Ativos analisados", f"{len(met)}", delta_text=f"{(met['setor'] != 'Não mapeado').sum()} com setor", badge_tone="acc", context="no período e filtros"),
        KPI("Maior CAGR", best["ticker"], best["cagr"], context=f"{fmt.pct(best['retorno_total'], 0, True)} no total", small=True),
        KPI("Menor CAGR", worst["ticker"], worst["cagr"], context=f"{fmt.pct(worst['retorno_total'], 0, True)} no total", small=True),
        KPI("Maior Sharpe", top_sh["ticker"], delta_text=fmt.num(top_sh["sharpe"], 2), badge_tone="pos", context="excesso sobre CDI", small=True),
        KPI("CAGR mediano", fmt.pct(met["cagr"].median(), 1, True), delta_text=f"vol. {fmt.pct(met['vol_anual'].median(), 0)}", badge_tone="neu", context="ativo típico"),
    ])

    # ---------------- comparação Base 100
    if not sel:
        st.info("Escolha ativos na barra lateral para comparar.")
    else:
        px = data.asset_prices(tuple(sel), a0.date(), a1.date())
        wide = aa.wide_prices(px)
        janela = st.segmented_control("Janela da comparação", ["Comum a todos", "Própria de cada ativo"], default="Comum a todos", key="as_win")
        w = aa.common_window(wide) if janela == "Comum a todos" else wide
        if len(w) < 20:
            st.warning("Os ativos escolhidos têm pouca sobreposição de datas. Use 'Própria de cada ativo' ou mude a seleção.")
            w = wide
        b100 = aa.normalize_base100(w)
        with card("b100"):
            plot(charts.line_chart({t: b100[t].dropna() for t in b100.columns}, "Performance normalizada (Base 100)",
                                   f"Todos partem de 100 em {w.index.min():%d/%m/%Y}" if janela == "Comum a todos" else "Cada ativo parte de 100 no seu 1º pregão do período",
                                   log=c.f.log_scale, yfmt=",.0f", height=440, area_first=False), "as_b100")

        left, right = two_cols()
        with left, card("corr"):
            corr = aa.correlation(w)
            plot(charts.correlation_heatmap(corr, "Correlação dos retornos diários", "Pearson · mín. 126 pregões em comum · triângulo inferior", 440), "as_corr")
        with right, card("scatter"):
            sc = met[met["ticker"].isin(sel)].copy()
            sc["size"] = sc["volume_medio_mes"]
            ref = (float(met["vol_anual"].median()), float(met["cagr"].median()))
            plot(charts.risk_return_scatter(sc, "Risco × retorno", "Eixo X = vol. anualizada · Y = CAGR · tamanho = volume médio · linhas = mediana do universo",
                                            440, ref), "as_scatter")

    # ---------------- ranking e setores
    section_title("Ranking de rentabilidade", "ativos válidos no período e filtros")
    order = st.segmented_control("Ordenar por", ["CAGR", "Sharpe", "Volatilidade", "Max Drawdown"], default="CAGR", key="as_order") or "CAGR"
    col = {"CAGR": "cagr", "Sharpe": "sharpe", "Volatilidade": "vol_anual", "Max Drawdown": "max_drawdown"}[order]
    rk = met.sort_values(col, ascending=order in ("Volatilidade",)).head(100)
    show = rk[["ticker", "nome_empresarial", "setor", "inicio", "fim", "retorno_total", "cagr", "vol_anual", "sharpe", "max_drawdown"]].copy()
    show["nome_empresarial"] = show["nome_empresarial"].fillna("")
    for k in ("retorno_total", "cagr", "vol_anual", "max_drawdown"):
        show[k] = show[k] * 100
    st.dataframe(show, hide_index=True, width="stretch", height=400, column_config={
        "ticker": "Ticker", "nome_empresarial": "Empresa", "setor": "Setor",
        "inicio": st.column_config.DateColumn("Desde", format="MM/YYYY"), "fim": st.column_config.DateColumn("Até", format="MM/YYYY"),
        "retorno_total": st.column_config.NumberColumn("Retorno total (%)", format="%+.0f"),
        "cagr": st.column_config.ProgressColumn("CAGR (%)", format="%+.1f", min_value=-50, max_value=60),
        "vol_anual": st.column_config.NumberColumn("Vol. (%)", format="%.1f"),
        "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f"),
        "max_drawdown": st.column_config.NumberColumn("MDD (%)", format="%.1f"),
    })
    download_csv(met, "ranking_ativos.csv")

    sect = aa.sector_summary(met, dim)
    if not sect.empty:
        left, right = two_cols((3, 2))
        with left, card("sect"):
            sect = sect[sect["ativos"] >= 3]
            plot(charts.diverging_bars(sect["setor"], sect["cagr_mediano"], "CAGR mediano por setor", "Setores com ≥ 3 ativos válidos · setor CVM (FCA)",
                                       max(340, 26 * len(sect)), horizontal=True, text_fmt=lambda v: f"{v * 100:+.1f}%".replace(".", ",")), "as_sect")
        with right:
            cov = (universe["setor"] != "Não mapeado").mean()
            note(f"<b>Cobertura setorial:</b> {fmt.pct(cov, 0)} dos ativos líquidos têm setor mapeado no cadastro da CVM (tabela ticker_cia do Trader). "
                 "FII e companhias sem cadastro FCA aparecem como 'Não mapeado' e ficam fora desta análise.")
            st.dataframe(sect.assign(cagr_mediano=sect["cagr_mediano"] * 100, vol_mediana=sect["vol_mediana"] * 100)[["setor", "ativos", "cagr_mediano", "vol_mediana", "sharpe_mediano"]],
                         hide_index=True, width="stretch", height=360, column_config={
                             "setor": "Setor", "ativos": "Nº", "cagr_mediano": st.column_config.NumberColumn("CAGR med. (%)", format="%+.1f"),
                             "vol_mediana": st.column_config.NumberColumn("Vol. med. (%)", format="%.1f"),
                             "sharpe_mediano": st.column_config.NumberColumn("Sharpe med.", format="%.2f")})
    footer(SOURCES, c.updated)
