"""Série OFICIAL do Ibovespa publicada pela B3 (estatísticas de índices).

Endpoint público usado pela página "Índices > Estatísticas históricas" da B3:
GetPortfolioDay/<base64 {"index","language","year"}> devolve uma tabela dia × mês com o
fechamento diário do índice no ano.
"""
from __future__ import annotations

import base64
import json
from datetime import date

import pandas as pd

from etl.sources.http import get_json

URL = "https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/"
SOURCE = "B3 - Estatísticas históricas de índices (Ibovespa)"


def _parse_br_number(value: str | None) -> float | None:
    if value in (None, "", "-"):
        return None
    return float(value.replace(".", "").replace(",", "."))


def parse_year(payload: dict, year: int) -> pd.DataFrame:
    rows = []
    for item in payload.get("results", []):
        day = int(item["day"])
        for month in range(1, 13):
            val = _parse_br_number(item.get(f"rateValue{month}"))
            if val is None:
                continue
            try:
                rows.append((date(year, month, day), val))
            except ValueError:  # dia inexistente (ex.: 31/04) não deveria ter valor
                raise ValueError(f"Data inválida na resposta da B3: {day}/{month}/{year}")
    return pd.DataFrame(rows, columns=["data", "fechamento"])


def fetch_ibovespa(start_year: int = 1994, end_year: int | None = None, index: str = "IBOVESPA") -> pd.DataFrame:
    end_year = end_year or date.today().year
    frames = []
    for year in range(start_year, end_year + 1):
        token = base64.b64encode(json.dumps({"index": index, "language": "pt-br", "year": str(year)}).encode()).decode()
        frames.append(parse_year(get_json(URL + token), year))
    df = pd.concat(frames, ignore_index=True).sort_values("data").reset_index(drop=True)
    df["data"] = pd.to_datetime(df["data"])
    df["fonte"] = SOURCE
    return df
