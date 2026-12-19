"""Séries do Banco Central (SGS) via API pública.

12  = CDI diário (% a.d.)          432 = Meta da Selic (% a.a.)
433 = IPCA (% a.m.)
A API limita consultas diárias a 10 anos por chamada: buscamos em blocos.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from etl.sources.http import get_json

URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
SERIES = {12: "CDI diário (% a.d.)", 432: "Meta Selic (% a.a.)", 433: "IPCA (% a.m.)"}


def fetch_sgs(codigo: int, start: date, end: date | None = None, block_years: int = 9) -> pd.DataFrame:
    end = end or date.today()
    frames = []
    cur = start
    while cur <= end:
        stop = min(date(cur.year + block_years, 12, 31), end)
        data = get_json(
            URL.format(codigo=codigo),
            params={"formato": "json", "dataInicial": cur.strftime("%d/%m/%Y"), "dataFinal": stop.strftime("%d/%m/%Y")},
        )
        if data:
            frames.append(pd.DataFrame(data))
        cur = date(stop.year + 1, 1, 1)
    if not frames:
        raise RuntimeError(f"SGS {codigo}: nenhum dado retornado")
    df = pd.concat(frames, ignore_index=True)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = pd.to_numeric(df["valor"], errors="raise")
    df = df.drop_duplicates("data").sort_values("data").reset_index(drop=True)
    df["codigo"] = codigo
    df["serie"] = SERIES.get(codigo, str(codigo))
    return df[["codigo", "serie", "data", "valor"]]
