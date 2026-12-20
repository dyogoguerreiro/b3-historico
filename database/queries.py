"""Consultas SQL centralizadas.

Todas as consultas usam parâmetros vinculados (sqlalchemy.text + :param); nunca
interpolação de strings com entrada do usuário — proteção contra SQL Injection.
Nomes de tabela/série vêm apenas de listas fixas (whitelist) validadas antes do uso.
"""
from __future__ import annotations

from sqlalchemy import text

# ---------------------------------------------------------------- Trader (extração, somente leitura)
TRADER_INDICE_MERCADO = text(
    """
    select data, retorno, acoes, sobem, caem, pct_acima_mm200, novas_maximas, novas_minimas
    from analise.indice_mercado
    where data >= :inicio
    order by data
    """
)

# ETFs: codbdi 14 (até 08/2019) e 2 (depois) — ler os dois; 1 linha por dia (maior volume)
TRADER_ETFS = text(
    """
    select distinct on (ticker, data)
           ticker, data, preult / fatcot::numeric as fechamento, voltot as volume
    from b3.cotacao
    where tpmerc = 10 and codbdi in (2, 14) and ticker = any(:tickers) and preult > 0
    order by ticker, data, voltot desc
    """
)

TRADER_ATIVOS = text(
    """
    select l.ticker, l.vol_medio_21, l.vol_atual_21, l.primeira_data, l.ultima_data, l.pregoes,
           t.nome_empresarial, t.setor_atividade, t.segmento, t.cd_cvm,
           u.codbdi, u.especi
    from analise.liquidez l
    left join analise.ticker_cia t using (ticker)
    left join lateral (
        select p.codbdi, p.especi from analise.preco_ajustado p
        where p.ticker = l.ticker order by p.data desc limit 1
    ) u on true
    """
)

TRADER_PRECOS_UNIVERSO = text(
    """
    select p.ticker, p.data, p.fechamento, p.fechamento_bruto, p.volume
    from analise.preco_ajustado p
    join analise.liquidez l using (ticker)
    where l.vol_medio_21 >= :min_vol and l.pregoes >= :min_pregoes and p.data >= :inicio
    order by p.ticker, p.data
    """
)

TRADER_VOLUME_MERCADO = text(
    """
    select data, sum(volume) as volume, count(*) as ativos_negociados
    from analise.preco_ajustado
    where data >= :inicio
    group by data
    order by data
    """
)

# Notícias e agentes: tabelas criadas pelo Trader; se ainda não existirem, o extract grava vazio
TRADER_NOTICIAS = text(
    """
    select id, publicado, regiao, fonte, titulo, link, array_to_string(temas, ',') as temas,
           array_to_string(tickers, ',') as tickers, tom, impacto
    from noticias.noticia
    where publicado >= now() - interval '90 days'
    """
)

TRADER_SINAIS = text(
    """
    select id, data, ticker, acao, preco_ref::float8 as preco_ref, stop::float8 as stop, alvo::float8 as alvo, quantidade,
           nota::float8 as nota, nota_tecnico::float8 as nota_tecnico, nota_fundamentos::float8 as nota_fundamentos,
           nota_noticias::float8 as nota_noticias, motivos::text as motivos, regime, status
    from agentes.sinal
    where data >= current_date - 180
    """
)

TRADER_PATRIMONIO = text(
    """
    select data, caixa::float8 as caixa, posicoes::float8 as posicoes, total::float8 as total,
           exposicao_pct::float8 as exposicao_pct, regime
    from agentes.patrimonio
    """
)

# ---------------------------------------------------------------- Supabase (leitura pelo app)
ALLOWED_TABLES = {
    "dim_ativo",
    "dim_evento",
    "fato_indice_diario",
    "fato_preco_diario",
    "fato_retorno_mensal",
    "fato_amplitude",
    "fato_macro_diario",
    "fato_macro_mensal",
    "fato_mercado_diario",
    "meta_carga",
    "fato_noticia",
    "fato_sinal",
    "fato_patrimonio_agentes",
}

APP_PRECOS_ATIVOS = text(
    """
    select ticker, data, fechamento, volume
    from b3hist.fato_preco_diario
    where ticker = any(:tickers) and data between :inicio and :fim
    order by ticker, data
    """
)


def select_all(table: str) -> str:
    """SELECT de uma tabela da whitelist (o nome nunca vem do usuário sem validação)."""
    if table not in ALLOWED_TABLES:
        raise ValueError(f"Tabela não permitida: {table!r}")
    return f"select * from b3hist.{table}"
