"""Dashboard 8 — Metodologia e dados."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import data
from components import formatting as fmt
from components.cards import KPI, esc, info_card, kpi_row, page_header, section_title
from components.layout import footer, two_cols
from dashboards._common import SOURCES, ctx
from database import repository as repo

FORMULAS = [
    ("Retorno simples", r"r_t = \frac{P_t}{P_{t-1}} - 1", "Variação percentual entre dois fechamentos consecutivos."),
    ("Retorno acumulado", r"R_{0,T} = \frac{P_T}{P_0} - 1 = \prod_{t=1}^{T}(1+r_t) - 1", "Quanto o índice rendeu entre o início e o fim."),
    ("CAGR", r"\text{CAGR} = \left(\frac{P_T}{P_0}\right)^{1/\text{anos}} - 1", "Taxa anual composta equivalente (anos = dias corridos ÷ 365,25)."),
    ("Volatilidade anualizada", r"\sigma_{a} = \sigma_{d}\,\sqrt{252}", "Desvio-padrão amostral dos retornos diários × raiz do nº de pregões no ano."),
    ("Drawdown", r"DD_t = \frac{P_t}{\max_{s \le t} P_s} - 1, \qquad MDD = \min_t DD_t", "Distância do último topo; MDD = pior queda do período."),
    ("Índice de Sharpe", r"S = \frac{\overline{(r_t - r^{f}_t)}}{\sigma(r_t - r^{f}_t)}\,\sqrt{252}", "Excesso de retorno sobre o CDI por unidade de risco (r^f = CDI diário, BCB/SGS 12)."),
    ("Sortino", r"S_o = \frac{\overline{(r_t - r^{f}_t)}}{\sqrt{\overline{\min(r_t - r^f_t,0)^2}}}\,\sqrt{252}", "Como o Sharpe, mas penaliza só a volatilidade das quedas."),
    ("VaR / CVaR históricos", r"\text{VaR}_{\alpha} = Q_{1-\alpha}(r), \qquad \text{CVaR}_{\alpha} = E[\,r \mid r \le \text{VaR}_{\alpha}\,]", "Perda diária que não foi superada em α% dos dias e a perda média além dela."),
    ("Assimetria e curtose", r"g_1 = \frac{E[(r-\mu)^3]}{\sigma^3}, \qquad g_2 = \frac{E[(r-\mu)^4]}{\sigma^4} - 3", "Estimadores amostrais sem viés (scipy). g₂ > 0 indica caudas mais pesadas que a normal."),
    ("Correlação de Pearson", r"\rho_{xy} = \frac{\text{cov}(r_x, r_y)}{\sigma_x \sigma_y}", "Calculada sobre retornos diários na janela comum (mín. 126 pregões)."),
]


def render() -> None:
    c = ctx()
    idx = data.table("fato_indice_diario")
    dim = data.assets()
    monthly = data.table("fato_retorno_mensal")
    ev = data.events()
    rep = repo.quality_report()
    ibov = idx[idx["serie"] == "IBOV"]
    page_header("Metodologia e dados", "Origem dos dados, tratamento, fórmulas dos indicadores e limitações conhecidas.",
                {"Fonte de leitura": "Supabase" if repo.source() == "supabase" else "arquivos locais (dev)"})

    n_rows = sum(rep.get("linhas", {}).values()) if rep else len(idx) + len(monthly)
    kpi_row([
        KPI("Registros processados", f"{n_rows:,}".replace(",", "."), delta_text="ETL validado" if rep.get("aprovado") else "ver validação",
            badge_tone="pos" if rep.get("aprovado") else "warn", context="todas as tabelas", small=True),
        KPI("Data inicial", fmt.dt(ibov["data"].min()), delta_text="Plano Real", badge_tone="acc", context="início da análise", small=True),
        KPI("Data final", fmt.dt(ibov["data"].max()), delta_text=f"{len(ibov):,} pregões".replace(",", "."), badge_tone="neu", context="Ibovespa oficial", small=True),
        KPI("Ativos no universo", str(int(dim["no_universo"].sum())), delta_text=f"{int(dim['serie_diaria'].sum())} com série diária", badge_tone="neu",
            context="liquidez ≥ R$ 1 mi/dia", small=True),
        KPI("Última carga", c.updated, delta_text=f"{len(ev)} eventos", badge_tone="neu", context="catálogo de crises", small=True),
    ])

    left, right = two_cols()
    with left:
        info_card("Origem dos dados", "<ul>"
                  "<li><b>Ibovespa oficial</b> — B3, estatísticas históricas de índices (fechamento diário). Conferido contra Yahoo Finance (^BVSP): "
                  "razão mediana 1,0000 e correlação dos retornos 0,999.</li>"
                  "<li><b>Ações, FII e ETFs</b> — banco do projeto <b>Trader</b> (PostgreSQL), carregado dos arquivos COTAHIST da B3; preços ajustados por "
                  "desdobramentos e grupamentos (analise.preco_ajustado). Acesso <b>somente leitura</b>: o banco original não é alterado.</li>"
                  "<li><b>CDI diário</b> (SGS 12), <b>meta Selic</b> (SGS 432) e <b>IPCA</b> (SGS 433) — API pública do Banco Central.</li>"
                  "<li><b>Setores</b> — cadastro FCA da CVM, via Trader (analise.ticker_cia).</li>"
                  "<li><b>Contexto das crises</b> — fontes citadas em cada evento (BCB, FMI, Fed, NBER, FGV, imprensa econômica).</li></ul>")
        info_card("Pipeline ETL", "<p><b>Extract</b> (Trader em transação read-only + APIs B3/BCB) → <b>data/raw</b> (parquet) → "
                  "<b>Transform</b> (ajuste de escala do Ibovespa, filtro de saltos, agregações) → <b>Validate</b> (regras de integridade; falha crítica "
                  "interrompe) → <b>Load</b> (upsert idempotente no Supabase, schema <code>b3hist</code>, registro em <code>meta_carga</code>).</p>")
    with right:
        info_card("Tratamento e regras de integridade", "<ul>"
                  "<li>Análise a partir de 04/07/1994: antes do Plano Real as moedas não são comparáveis.</li>"
                  "<li>Ibovespa B3: valores anteriores a 03/03/1997 divididos por 10 (mudança de escala do índice nessa data).</li>"
                  "<li>Saltos suspeitos em ativos (retorno &gt; +200% ou &lt; −80%; |r| &gt; 50% revertido &gt; 30% no pregão seguinte; retorno após "
                  "lacuna &gt; 30 dias) têm o retorno excluído das estatísticas e são registrados. Nada é preenchido com dado inventado.</li>"
                  "<li>ETFs lidos com codbdi 2 e 14 (a B3 mudou a classificação em 08/2019).</li>"
                  "<li>Meta Selic: mantida até a próxima decisão do Copom (regra da própria série).</li></ul>")
        if rep:
            items = "".join(f"<li>{'✅' if ch['ok'] else ('⚠️' if not ch['critico'] else '❌')} {esc(ch['nome'])} — <span style='color:#64748B'>{esc(ch['detalhe'])}</span></li>"
                            for ch in rep.get("checks", []))
            info_card(f"Validação do último ETL · {pd.Timestamp(rep['executado_em']):%d/%m/%Y %H:%M}", f"<ul>{items}</ul>")

    section_title("Fórmulas dos indicadores", "")
    cols = st.columns(2, gap="medium")
    for i, (name, tex, desc) in enumerate(FORMULAS):
        with cols[i % 2], st.container(key=f"card_f{i}"):
            st.markdown(f"**{name}**")
            st.latex(tex)
            st.caption(desc)

    section_title("Limitações", "o que os dados não permitem afirmar")
    info_card("Limitações conhecidas", "<ul>"
              "<li><b>Sem dividendos/JCP</b> nos ativos: o retorno é de preço e subestima o retorno total, sobretudo de pagadoras de dividendos. "
              "O Ibovespa oficial já é um índice de retorno total (reinveste proventos).</li>"
              "<li><b>Índice igual-ponderado</b> do Trader tem poucas ações entre 1994 e ~2000 (6 a ~40): use com cautela nesse trecho.</li>"
              "<li><b>Setores</b> mapeados só para companhias com cadastro FCA; FII e parte das ações ficam como 'Não mapeado'.</li>"
              "<li><b>Série diária</b> no app limitada aos 300 ativos mais líquidos (limite do plano gratuito do Supabase); rankings usam retornos mensais de todo o universo.</li>"
              "<li><b>Sobrevivência:</b> o universo inclui empresas que deixaram a bolsa, mas só enquanto foram negociadas; empresas que faliram "
              "aparecem com a queda registrada até a última cotação.</li>"
              "<li><b>Causalidade:</b> eventos e regimes são analisados como associação temporal; não há modelo causal.</li></ul>")

    with st.expander("Catálogo de eventos e referências"):
        for _, e in ev.iterrows():
            links = " · ".join(f"[{f.get('fonte', 'fonte')}]({f.get('url', '')})" for f in e["fontes"])
            st.markdown(f"**{e['nome']}** ({e['inicio']:%d/%m/%Y} → {e['fim']:%d/%m/%Y}) — {links}")
    footer(SOURCES, c.updated)
