"""LOAD: carrega data/processed no Supabase (schema b3hist) com upsert idempotente.

Estratégia: COPY para tabela temporária + INSERT ... ON CONFLICT DO UPDATE, em transação
por tabela. Cada carga é registrada em b3hist.meta_carga (ok/erro). Roda só localmente,
com a credencial de dono (SUPABASE_ADMIN_DB_URL), nunca no Streamlit Cloud.
"""
from __future__ import annotations

import io
import logging

import pandas as pd
from sqlalchemy import text

from config.settings import PROCESSED_DIR, ROOT
from database.connection import supabase_admin_engine

log = logging.getLogger(__name__)
SQL_DIR = ROOT / "database" / "sql"

# tabela destino -> (arquivo processed, chave primária, colunas)
TABLES: dict[str, tuple[str, list[str], list[str]]] = {
    "dim_ativo": ("ativos", ["ticker"], ["ticker", "nome_empresarial", "setor", "segmento", "tipo", "cd_cvm", "primeira_data", "ultima_data", "pregoes", "vol_medio_21", "vol_atual_21", "no_universo", "serie_diaria", "saltos_suspeitos"]),
    "fato_indice_diario": ("indice_diario", ["serie", "data"], ["serie", "data", "fechamento", "retorno", "fonte"]),
    "fato_preco_diario": ("precos_diario", ["ticker", "data"], ["ticker", "data", "fechamento", "fechamento_ajustado", "volume", "retorno"]),
    "fato_retorno_mensal": ("retorno_mensal", ["ticker", "mes"], ["ticker", "mes", "retorno", "volume"]),
    "fato_amplitude": ("amplitude", ["data"], ["data", "acoes", "sobem", "caem", "pct_acima_mm200", "novas_maximas", "novas_minimas"]),
    "fato_mercado_diario": ("mercado_diario", ["data"], ["data", "volume", "ativos_negociados"]),
    "fato_macro_diario": ("macro_diario", ["data"], ["data", "cdi_dia", "cdi_aa", "selic_meta_aa"]),
    "fato_macro_mensal": ("macro_mensal", ["mes"], ["mes", "ipca_mes", "ipca_12m", "cdi_mes", "cdi_12m"]),
    "dim_evento": ("eventos", ["id"], ["id", "nome", "categoria", "inicio", "fim", "descricao", "fontes"]),
    "fato_noticia": ("noticias", ["id"], ["id", "publicado", "regiao", "fonte", "titulo", "link", "temas", "tickers", "tom", "impacto"]),
    "fato_sinal": ("sinais", ["id"], ["id", "data", "ticker", "acao", "preco_ref", "stop", "alvo", "quantidade", "nota", "nota_tecnico",
                                      "nota_fundamentos", "nota_noticias", "motivos", "regime", "status"]),
    "fato_patrimonio_agentes": ("patrimonio_agentes", ["data"], ["data", "caixa", "posicoes", "total", "exposicao_pct", "regime"]),
}
# tabelas que o Trader recalcula: apaga a janela recebida antes do upsert (evita sinais duplicados)
SUBSTITUIR = {"fato_sinal": "delete from b3hist.fato_sinal where data >= %s"}
# tabelas diárias: o que sai da janela do Trader é apagado no Supabase (plano gratuito tem 500 MB)
LIMPEZA = {
    "fato_noticia": "delete from b3hist.fato_noticia where publicado < now() - interval '90 days'",
    "fato_sinal": "delete from b3hist.fato_sinal where data < current_date - 180",
}


def apply_schema(engine) -> None:
    # cursor cru e sem parâmetros: os scripts usam format('%I'), que o psycopg2
    # trataria como marcador de parâmetro se recebesse um dicionário
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        for f in sorted(SQL_DIR.glob("*.sql")):
            cur.execute(f.read_text(encoding="utf-8"))
            log.info("SQL aplicado: %s", f.name)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def _copy_upsert(raw_conn, table: str, keys: list[str], cols: list[str], df: pd.DataFrame) -> None:
    buf = io.StringIO()
    df = df[cols].copy()
    # datas com hora (timestamptz): o date_format abaixo cortaria a hora, então vão como texto ISO
    for c in df.columns:
        if isinstance(df[c].dtype, pd.DatetimeTZDtype):
            df[c] = df[c].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    # inteiros com lacunas viram float no pandas ("497.0"); o COPY rejeita em colunas integer
    for c in df.select_dtypes("float").columns:
        s = df[c].dropna()
        if len(s) and (s == s.round()).all():
            df[c] = df[c].astype("Int64")
    df.to_csv(buf, index=False, header=False, na_rep="\\N", date_format="%Y-%m-%d")
    buf.seek(0)
    cur = raw_conn.cursor()
    tmp = f"tmp_{table}"
    cur.execute(f"create temp table {tmp} (like b3hist.{table} including defaults) on commit drop")
    cur.copy_expert(f"copy {tmp} ({', '.join(cols)}) from stdin with (format csv, null '\\N')", buf)
    updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in keys) or f"{keys[0]} = excluded.{keys[0]}"
    cur.execute(
        f"insert into b3hist.{table} ({', '.join(cols)}) select {', '.join(cols)} from {tmp} "
        f"on conflict ({', '.join(keys)}) do update set {updates}"
    )


def load(tables: list[str] | None = None) -> dict[str, int]:
    engine = supabase_admin_engine()
    apply_schema(engine)
    done: dict[str, int] = {}
    # dim_ativo primeiro (chave estrangeira das tabelas de fato); inclui ETFs como tipo ETF
    for table in tables or list(TABLES):
        source, keys, cols = TABLES[table]
        path = PROCESSED_DIR / f"{source}.parquet"
        df = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=cols)
        if df.empty and table in LIMPEZA | {"fato_patrimonio_agentes": ""}:
            log.info("Sem dados para %s: pulando", table)
            continue
        if table == "dim_ativo":
            df = df[df["no_universo"] | df["serie_diaria"]]
        if table == "fato_retorno_mensal":
            ativos = pd.read_parquet(PROCESSED_DIR / "ativos.parquet")
            df = df[df["ticker"].isin(ativos.loc[ativos["no_universo"], "ticker"])]
        raw = engine.raw_connection()
        try:
            if table in SUBSTITUIR and len(df):  # o Trader refaz os sinais do dia: troca a janela inteira
                raw.cursor().execute(SUBSTITUIR[table], (df["data"].min(),))
            _copy_upsert(raw, table, keys, cols, df)
            if table in LIMPEZA:
                raw.cursor().execute(LIMPEZA[table])
            raw.commit()
            status, msg = "ok", None
            done[table] = len(df)
            log.info("Carregado %s: %s linhas", table, len(df))
        except Exception as exc:  # noqa: BLE001
            raw.rollback()
            status, msg = "erro", type(exc).__name__
            log.error("Erro ao carregar %s: %s", table, exc)
        finally:
            raw.close()
        with engine.begin() as conn:
            conn.execute(
                text("insert into b3hist.meta_carga (tabela, linhas, origem, status, mensagem) values (:t, :n, :o, :s, :m)"),
                {"t": table, "n": len(df), "o": f"processed/{source}.parquet", "s": status, "m": msg},
            )
        if status == "erro":
            raise RuntimeError(f"Carga interrompida em {table}")
    return done
