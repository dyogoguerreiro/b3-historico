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
