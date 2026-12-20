"""Dashboard — Notícias do Brasil e do mundo que podem mexer com a bolsa (coleta diária automática)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts, data
from components import formatting as fmt
from components.cards import KPI, esc, kpi_row, note, page_header, section_title
from components.layout import card, footer, plot, two_cols

FONTES = "InfoMoney · Money Times · Exame · Agência Brasil · BBC · CNBC · MarketWatch · Google Notícias (RSS)"
TOM = {1: ("positivo", "pos"), 0: ("neutro", "neu"), -1: ("negativo", "neg")}


def _lista(df: pd.DataFrame, limite: int = 60) -> None:
    linhas = []
    for r in df.head(limite).itertuples():
        link = r.link if isinstance(r.link, str) and r.link.startswith(("https://", "http://")) else "#"
        rotulo, classe = TOM.get(int(r.tom), TOM[0])
        temas = "".join(f"<span class='badge neu'>{esc(t)}</span> " for t in (r.temas or "").split(",") if t)
        ticks = "".join(f"<span class='badge acc'>{esc(t)}</span> " for t in (r.tickers or "").split(",") if t)
        hora = r.publicado.strftime("%d/%m %H:%M") if pd.notna(r.publicado) else "—"
        linhas.append(
            f"<div class='info-card' style='margin-bottom:8px'>"
            f"<div style='display:flex;justify-content:space-between;gap:12px'>"
            f"<a href='{esc(link)}' target='_blank' rel='noopener noreferrer' style='font-weight:600'>{esc(r.titulo)}</a>"
            f"<span class='mono' style='white-space:nowrap'>{'●' * int(r.impacto)}{'○' * (3 - int(r.impacto))}</span></div>"
            f"<div style='margin-top:6px;font-size:.85em'><span class='mono'>{esc(hora)}</span> · {esc(r.fonte)} · {esc(r.regiao)} · "
            f"<span class='{classe}'>{rotulo}</span><br>{temas}{ticks}</div></div>"
        )
    st.markdown("".join(linhas) or "<p>Sem notícias para o filtro escolhido.</p>", unsafe_allow_html=True)


def render() -> None:
    n = data.table("fato_noticia")
    page_header("Notícias que mexem com a bolsa", "Brasil e mundo, coletadas todo dia às 07:30 e classificadas por tema, tom e impacto.",
                {"Notícias (90 dias)": f"{len(n):,}".replace(",", ".")})
    if n.empty:
        note("A primeira coleta de notícias ainda não chegou ao banco do app.")
        return
    n = n.sort_values("publicado", ascending=False)
    ult = n["publicado"].max()
    h24 = n[n["publicado"] >= ult - pd.Timedelta(hours=24)]
    kpi_row([
        KPI("Notícias em 24 h", str(len(h24)), delta_text=f"{int((h24['impacto'] >= 2).sum())} de alto impacto", badge_tone="warn", context="", small=True),
        KPI("Tom Brasil (24 h)", fmt.num(h24.loc[h24.regiao == "Brasil", "tom"].mean(), 2), delta_text="-1 a +1", badge_tone="neu", context="média", small=True),
        KPI("Tom Mundo (24 h)", fmt.num(h24.loc[h24.regiao == "Mundo", "tom"].mean(), 2), delta_text="-1 a +1", badge_tone="neu", context="média", small=True),
        KPI("Última notícia", ult.strftime("%d/%m %H:%M"), delta_text="horário de Brasília", badge_tone="acc", context="", small=True),
    ])

    temas = n[n["publicado"] >= ult - pd.Timedelta(days=7)].assign(tema=lambda d: d["temas"].fillna("").str.split(",")).explode("tema")
    temas = temas[temas["tema"] != ""].groupby("tema").agg(qtd=("id", "size"), tom=("tom", "mean")).sort_values("qtd", ascending=False)
    left, right = two_cols((1, 2))
    with left, card("temas"):
        section_title("Temas da semana", "tom médio (-1 negativo, +1 positivo)")
        if len(temas):
            plot(charts.diverging_bars([f"{t} ({q})" for t, q in temas["qtd"].items()], temas["tom"].round(2).tolist(), "",
                                       horizontal=True, height=420, text_fmt=lambda v: f"{v:+.2f}"), key="temas")
    with right, card("lista"):
        section_title("Notícias", "mais recentes primeiro; ●●● = impacto alto")
        c1, c2, c3, c4 = st.columns([1, 1, 1, 1.4])
        regiao = c1.selectbox("Região", ["Todas", "Brasil", "Mundo"], key="nt_reg")
        imp = c2.selectbox("Impacto mínimo", [0, 1, 2, 3], index=1, key="nt_imp")
        tema = c3.selectbox("Tema", ["Todos"] + list(temas.index), key="nt_tema")
        busca = c4.text_input("Buscar (título ou ticker)", key="nt_busca", max_chars=40).strip()
        f = n[n["impacto"] >= imp]
        if regiao != "Todas":
            f = f[f["regiao"] == regiao]
        if tema != "Todos":
            f = f[f["temas"].fillna("").str.split(",").apply(lambda x: tema in x)]
        if busca:
            f = f[f["titulo"].str.contains(busca, case=False, regex=False) | f["tickers"].fillna("").str.contains(busca.upper(), regex=False)]
        _lista(f)
    note("Classificação automática por palavras-chave (transparente e simples); serve de insumo para os agentes, não substitui a leitura.")
    footer(FONTES, data.last_update())
