"""Dashboard 6 — Comparação histórica (período A × período B e regimes macro)."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from analysis import market_analysis as ma
from analysis import market_cycles as mc
from components import charts, data
from components import formatting as fmt
from components.cards import note, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx

MODES = ["Ano", "Década", "Ciclo bull/bear", "Datas livres"]
COLORS = {"A": "#3B82F6", "B": "#F59E0B"}


def _options(full: pd.Series, mode: str) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    if mode == "Ano":
        return {str(y): (pd.Timestamp(y, 1, 1), pd.Timestamp(y, 12, 31)) for y in sorted(set(full.index.year), reverse=True)}
    if mode == "Década":
        decs = sorted({(y // 10) * 10 for y in full.index.year}, reverse=True)
        return {f"{d}s": (pd.Timestamp(d, 1, 1), pd.Timestamp(d + 9, 12, 31)) for d in decs}
    ph = mc.bull_bear_phases(full)
    return {f"{r.fase} {r.inicio:%m/%Y}–{r.fim:%m/%Y} ({r.retorno * 100:+.0f}%)": (r.inicio, r.fim) for r in ph.iloc[::-1].itertuples()}


def _picker(col, full: pd.Series, mode: str, label: str, default_idx: int):
    with col:
        if mode == "Datas livres":
            d0, d1 = full.index.min().date(), full.index.max().date()
            dflt = (date(2008, 1, 1), date(2009, 12, 31)) if label == "A" else (date(2020, 1, 1), date(2021, 12, 31))
            v = st.date_input(f"Período {label}", value=dflt, min_value=d0, max_value=d1, format="DD/MM/YYYY", key=f"cp_d{label}")
            if not (isinstance(v, (tuple, list)) and len(v) == 2):
                st.stop()
            return f"{v[0]:%d/%m/%Y}–{v[1]:%d/%m/%Y}", pd.Timestamp(v[0]), pd.Timestamp(v[1])
        opts = _options(full, mode)
        keys = list(opts)
        k = st.selectbox(f"Período {label}", keys, index=min(default_idx, len(keys) - 1), key=f"cp_{mode}_{label}")
        return k, *opts[k]


def render() -> None:
    c = ctx()
    full = c.full
    page_header("Comparação histórica", "Compare dois períodos lado a lado, partindo do mesmo ponto (Base 100), e o desempenho sob regimes de juros e inflação.",
                {"Série": c.serie})

    mode = st.segmented_control("Comparar por", MODES, default="Ano", key="cp_mode") or "Ano"
    ca, cb = st.columns(2, gap="medium")
    defaults = {"Ano": (1, 2), "Década": (0, 2), "Ciclo bull/bear": (0, 2), "Datas livres": (0, 0)}[mode]
    la, a0, a1 = _picker(ca, full, mode, "A", defaults[0])
    lb, b0, b1 = _picker(cb, full, mode, "B", defaults[1])
    sa, sb = full.loc[a0:a1], full.loc[b0:b1]
    if len(sa) < 5 or len(sb) < 5:
        st.warning("Um dos períodos não tem dados suficientes na série escolhida.")
        st.stop()

    with card("b100"):
        curves = {f"A · {la}": sa / sa.iloc[0] * 100, f"B · {lb}": sb / sb.iloc[0] * 100}
        curves = {k: v.set_axis(range(len(v))) for k, v in curves.items()}
        plot(charts.base100_chart(curves, "Trajetórias normalizadas (Base 100)", "Ambas partem de 100 no primeiro pregão de cada período · eixo X em pregões",
                                  height=430, colors={f"A · {la}": COLORS["A"], f"B · {lb}": COLORS["B"]}), "cp_b100")

    fa, fb = ma.fact_sheet(sa, c.cdi), ma.fact_sheet(sb, c.cdi)
    cdi_a, cdi_b = ma.cagr_cdi(c.cdi, sa.index), ma.cagr_cdi(c.cdi, sb.index)
    rows = [
        ("Início", fmt.dt(fa["inicio"]), fmt.dt(fb["inicio"])),
        ("Fim", fmt.dt(fa["fim"]), fmt.dt(fb["fim"])),
        ("Pregões", str(fa["pregoes"]), str(fb["pregoes"])),
        ("Retorno total", fmt.pct(fa["retorno_total"], 1, True), fmt.pct(fb["retorno_total"], 1, True)),
        ("CAGR", fmt.pct(fa["cagr"], 1, True), fmt.pct(fb["cagr"], 1, True)),
        ("CDI no período (a.a.)", fmt.pct(cdi_a, 1), fmt.pct(cdi_b, 1)),
        ("Volatilidade anualizada", fmt.pct(fa["vol_anual"], 1), fmt.pct(fb["vol_anual"], 1)),
        ("Max Drawdown", fmt.pct(fa["max_drawdown"], 1), fmt.pct(fb["max_drawdown"], 1)),
        ("Sharpe (CDI)", fmt.num(fa["sharpe"], 2), fmt.num(fb["sharpe"], 2)),
        ("% meses positivos", fmt.pct(fa["pct_meses_positivos"], 0), fmt.pct(fb["pct_meses_positivos"], 0)),
    ]
    sheet = pd.DataFrame(rows, columns=["Métrica", f"A · {la}", f"B · {lb}"])
    left, right = two_cols((2, 3))
    with left, card("fact"):
        section_title("Fact sheet", "A × B")
        st.dataframe(sheet, hide_index=True, width="stretch", height=360)
        download_csv(sheet, "comparacao_periodos.csv")

    with right, card("regimes"):
        mm = data.macro_monthly()
        reg = st.segmented_control("Regime", ["Juros (CDI 12m)", "Inflação (IPCA 12m)"], default="Juros (CDI 12m)", key="cp_reg") or "Juros (CDI 12m)"
        if reg.startswith("Juros"):
            labels, med = ma.regime_labels(mm, "cdi_12m", "Juros altos", "Juros baixos")
        else:
            labels, med = ma.regime_labels(mm, "ipca_12m", "Inflação alta", "Inflação controlada")
        rr = ma.returns_by_regime(full, labels)
        plot(charts.grouped_bars(list(rr["regime"]), {"Retorno anualizado": list(rr["retorno_anualizado"]),
                                                      "Vol. anualizada": list(rr["vol_anual"])},
                                 f"Ibovespa por regime de {reg.split(' ')[0].lower()}",
                                 f"Meses classificados pela mediana histórica ({fmt.pct(med, 1)} em 12 meses) · série completa desde 1994", 340), "cp_reg_bars")
        st.caption(" · ".join(f"{r.regime}: {r.meses} meses, {fmt.pct(r.pct_meses_positivos, 0)} positivos" for r in rr.itertuples()))
    note("<b>Leitura:</b> regimes são definidos pela mediana histórica da variável — um critério simples e reprodutível. "
         "A diferença de retorno entre regimes é uma associação; juros e inflação andam junto com outros fatores (câmbio, crescimento, risco fiscal).")
    footer(SOURCES, c.updated)
