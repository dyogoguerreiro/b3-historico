"""Dashboard 3 — Crises e eventos econômicos."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from analysis import crisis_analysis as ca
from components import charts, data
from components import formatting as fmt
from components.cards import KPI, esc, info_card, kpi_row, note, page_header, section_title
from components.layout import card, download_csv, footer, plot, two_cols
from dashboards._common import SOURCES, ctx

CAT_LABEL = {
    "internacional": "Internacional",
    "doméstica-política": "Doméstica · política",
    "doméstica-econômica": "Doméstica · econômica",
    "política-monetária": "Política monetária",
    "sanitária": "Sanitária",
    "geopolítica": "Geopolítica",
}


def render() -> None:
    c = ctx()
    p = c.full  # crises usam a série completa (o contexto antes/depois precisa de dados fora do recorte)
    ev = data.events()
    table = ca.events_table(p, ev)
    page_header("Crises e eventos econômicos", "Comportamento do índice antes, durante e depois dos principais choques desde o Plano Real.",
                {"Série": c.serie, "Eventos": str(len(table)), "Janela": "antes 126 · depois 252 pregões"})

    names = dict(zip(table["id"], table["nome"]))
    default = "covid19_circuit_breakers_2020" if "covid19_circuit_breakers_2020" in names else table["id"].iloc[-1]
    sel = st.selectbox("Evento analisado", list(names), index=list(names).index(default), format_func=names.get, key="cr_sel")
    row = table.set_index("id").loc[sel]
    evrow = ev.set_index("id").loc[sel]

    kpi_row([
        KPI("Queda máxima no evento", fmt.pct(row["queda_max"], 1), row["queda_max"], delta_text=f"fundo {fmt.dt(row['fundo_data'])}",
            context="topo → fundo"),
        KPI("Pregões até o fundo", str(int(row["pregoes_ate_fundo"])), delta_text=fmt.dt(row["referencia_data"]), badge_tone="neu", context="a partir do topo"),
        KPI("Tempo de recuperação", fmt.months(row["pregoes_recuperacao"]) if row["recuperado"] else "não recuperado",
            delta_text=f"{int(row['pregoes_recuperacao'])} pregões" if row["recuperado"] else "em aberto", badge_tone="acc" if row["recuperado"] else "warn",
            context=f"volta ao topo em {fmt.dt(row['recuperacao_data'])}" if row["recuperado"] else "", small=True),
        KPI("Retorno 12 meses após o fundo", fmt.pct(row["retorno_depois"], 1, True), row["retorno_depois"],
            context="252 pregões" if row["depois_completo"] else "janela ainda incompleta"),
    ])

    # ---------------- linha do tempo
    with card("timeline"):
        fig = charts.line_chart({c.serie: p}, "Linha do tempo das crises", "Faixas âmbar = janelas dos eventos · destaque = evento selecionado · escala log",
                                log=True, height=420)
        charts.add_event_markers(fig, ev, highlight=sel)
        fig.update_xaxes(range=[p.index.min(), p.index.max()])
        plot(fig, "cr_tl")

    # ---------------- antes / durante / depois
    left, right = two_cols((2, 3))
    with left, card("phases"):
        plot(charts.grouped_bars(["Antes", "Durante", "Depois"], {names[sel]: [row["retorno_antes"], row["retorno_durante"], row["retorno_depois"]]},
                                 "Antes · durante · depois", "Antes = 126 pregões até o início · Durante = início → fundo · Depois = fundo + 252 pregões",
                                 380), "cr_bars")
    with right, card("base100"):
        anchor = st.segmented_control("Âncora t=0", ["Início do evento", "Fundo"], default="Fundo", key="cr_anchor") or "Fundo"
        a_date = row["fundo_data"] if anchor == "Fundo" else pd.Timestamp(row["inicio"])
        curve = ca.base100_path(p, a_date, before=126, after=504)
        markers = []
        if row["recuperado"]:
            rec_x = p.index.get_loc(row["recuperacao_data"]) - p.index.get_loc(p.index[p.index.searchsorted(a_date)])
            if rec_x in curve.index:
                markers.append({"x": rec_x, "y": float(curve.loc[rec_x]), "text": f"recuperação: {int(row['pregoes_recuperacao'])} pregões", "color": "#10B981"})
        plot(charts.base100_chart({names[sel]: curve}, "Curva Base 100", f"t=0 no {anchor.lower()} · nível 100 = fechamento em t=0 · marcador = volta ao topo pré-crise",
                                  height=380, markers=markers, colors={names[sel]: "#3B82F6"}), "cr_b100")

    # ---------------- contexto
    left, right = two_cols((3, 2))
    with left:
        fontes = "".join(f'<li><a href="{esc(f.get("url", ""))}" target="_blank" rel="noopener">{esc(f.get("titulo", "fonte"))}</a> — {esc(f.get("fonte", ""))}</li>'
                         for f in evrow["fontes"])
        info_card(f"Contexto histórico · {evrow['nome']}",
                  f"<p><b>{esc(CAT_LABEL.get(evrow['categoria'], evrow['categoria']))}</b> · janela {fmt.dt(evrow['inicio'])} → {fmt.dt(evrow['fim'])}</p>"
                  f"<p>{esc(evrow['descricao'])}</p><p style='margin-bottom:2px'><b>Referências</b></p><ul>{fontes}</ul>")
    with right:
        info_card("Como ler esta análise",
                  "<p>Os números mostram o que o índice fez <b>durante</b> a janela de cada evento. Coincidência no tempo não prova que o evento "
                  "causou o movimento: outros fatores simultâneos (juros, câmbio, fluxo externo) também atuam. As conclusões ficam no nível de "
                  "<b>associação temporal</b>, salvo quando as fontes citadas documentam a relação.</p>"
                  "<p>Topo pré-crise = maior fechamento entre 21 pregões antes do início e o fundo. Fundo = menor fechamento até 63 pregões após o fim da janela.</p>")

    # ---------------- comparativo de todas as crises
    section_title("Comparativo entre crises", "ordenado pela queda máxima")
    comp = table.sort_values("queda_max")
    with card("comp"):
        plot(charts.ranking_bars(comp["nome"], comp["queda_max"], "Queda máxima por evento", "Do topo pré-crise ao fundo", False,
                                 max(360, 30 * len(comp)), lambda v: f"{v * 100:.1f}%".replace(".", ",")), "cr_rank")
    note("<b>Atenção:</b> em eventos longos (ex.: bolha da internet 2000–2001) a janela engloba vários choques; em eventos recentes, "
         "a janela 'depois' pode estar incompleta.")
    show = comp[["nome", "categoria", "inicio", "referencia_data", "fundo_data", "queda_max", "pregoes_ate_fundo", "recuperacao_data",
                 "pregoes_recuperacao", "retorno_antes", "retorno_durante", "retorno_depois"]].copy()
    for col in ("queda_max", "retorno_antes", "retorno_durante", "retorno_depois"):
        show[col] = show[col] * 100
    st.dataframe(show, hide_index=True, width="stretch", height=420, column_config={
        "nome": "Evento", "categoria": "Categoria",
        "inicio": st.column_config.DateColumn("Início", format="DD/MM/YYYY"),
        "referencia_data": st.column_config.DateColumn("Topo pré-crise", format="DD/MM/YYYY"),
        "fundo_data": st.column_config.DateColumn("Fundo", format="DD/MM/YYYY"),
        "queda_max": st.column_config.NumberColumn("Queda máx. (%)", format="%.1f"),
        "pregoes_ate_fundo": st.column_config.NumberColumn("Pregões até fundo", format="%d"),
        "recuperacao_data": st.column_config.DateColumn("Recuperação", format="DD/MM/YYYY"),
        "pregoes_recuperacao": st.column_config.NumberColumn("Pregões p/ recuperar", format="%d"),
        "retorno_antes": st.column_config.NumberColumn("Antes (%)", format="%+.1f"),
        "retorno_durante": st.column_config.NumberColumn("Durante (%)", format="%+.1f"),
        "retorno_depois": st.column_config.NumberColumn("Depois (%)", format="%+.1f"),
    })
    download_csv(comp.drop(columns=["referencia_nivel", "fundo_nivel"]), f"crises_{c.serie}.csv")
    footer(SOURCES + " · contexto: fontes citadas em cada evento", c.updated)
