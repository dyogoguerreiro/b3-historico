"""Testes do ETL (regras de transformação/qualidade) e de segurança das consultas."""
import json

import numpy as np
import pandas as pd
import pytest

from components import formatting as fmt
from config.settings import PROCESSED_DIR
from database import queries as q
from etl import transform as tr
from etl.sources.b3_index import parse_year


# ---------------------------------------------------------------- transformação
def test_ibov_scale_break_adjusted():
    raw = pd.DataFrame({"data": ["1997-02-28", "1997-03-03"], "fechamento": [88_000.0, 8_950.0], "fonte": "B3"})
    raw = pd.concat([pd.DataFrame({"data": ["1994-07-04"], "fechamento": [40_000.0], "fonte": "B3"}), raw])
    out = tr.ibovespa(raw)
    assert out["fechamento"].tolist()[1] == pytest.approx(8_800.0)
    assert out["retorno"].iloc[-1] == pytest.approx(8_950 / 8_800 - 1)


def test_flag_suspect_returns_rules():
    df = pd.DataFrame({
        "ticker": ["A"] * 6,
        "data": pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-06", "2020-03-20", "2020-03-23"]),
        "retorno": [np.nan, 3.0, 0.6, -0.4, 0.01, 0.02],
    })
    flags = tr.flag_suspect_returns(df).tolist()
    # +300% (extremo), +60% seguido de -40% (reversão), retorno após lacuna > 30 dias
    assert flags == [False, True, True, False, True, False]


def test_parse_b3_payload():
    payload = {"results": [{"day": 1, "rateValue1": None, "rateValue2": "1.234,56"}, {"day": 31, "rateValue1": "2.000,00"}]}
    df = parse_year(payload, 2020)
    assert len(df) == 2 and df["fechamento"].tolist() == [1234.56, 2000.0]


# ---------------------------------------------------------------- segurança
def test_select_all_whitelist():
    assert q.select_all("dim_ativo") == "select * from b3hist.dim_ativo"
    with pytest.raises(ValueError):
        q.select_all("dim_ativo; drop table x")


def test_app_query_is_parameterized():
    sql = str(q.APP_PRECOS_ATIVOS)
    assert ":tickers" in sql and ":inicio" in sql and "%" not in sql


def test_ticker_input_validation(monkeypatch):
    from database import repository as repo

    captured = {}
    monkeypatch.setattr(repo, "source", lambda: "local")
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: captured.setdefault("filters", k.get("filters")) and pd.DataFrame(
        {"ticker": [], "data": pd.to_datetime([]), "fechamento": [], "volume": []}))
    repo.load_asset_prices(["PETR4", "X'; drop table--", "VALE3"], pd.Timestamp("2020-01-01").date(), pd.Timestamp("2021-01-01").date())
    assert captured["filters"] == [("ticker", "in", ["PETR4", "VALE3"])]


def test_no_secrets_in_repository_files():
    from config.settings import ROOT

    suspicious = ("password=", "senha=", "service_role", "eyJhbGci")
    for path in list(ROOT.glob("**/*.py")) + list(ROOT.glob("**/*.sql")) + list(ROOT.glob("*.toml")):
        if ".venv" in path.parts or path.name == "test_etl_seguranca.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        assert not any(s in text for s in suspicious), path


# ---------------------------------------------------------------- formatação pt-BR
def test_brazilian_formatting():
    assert fmt.num(1234.5, 2) == "1.234,50"
    assert fmt.pct(0.154, 1) == "15,4%"
    assert fmt.pct(-0.121, 1, sign=True) == "-12,1%"
    assert fmt.dt(pd.Timestamp("2020-03-23")) == "23/03/2020"
    assert fmt.pct(np.nan) == "—"


# ---------------------------------------------------------------- dados processados
needs_data = pytest.mark.skipif(not (PROCESSED_DIR / "indice_diario.parquet").exists(), reason="ETL não executado")


@needs_data
def test_processed_data_integrity():
    idx = pd.read_parquet(PROCESSED_DIR / "indice_diario.parquet")
    assert not idx.duplicated(["serie", "data"]).any()
    assert (idx["fechamento"] > 0).all()
    ibov = idx[idx["serie"] == "IBOV"]
    assert ibov["data"].min() == pd.Timestamp("1994-07-04")
    assert ibov["retorno"].dropna().abs().max() < 0.5
    rep = json.loads((PROCESSED_DIR / "_validacao.json").read_text(encoding="utf-8"))
    assert rep["aprovado"]


@needs_data
def test_known_market_facts():
    """Fatos públicos conferidos contra as fontes: fechamento de 26/10/2026 e pior ano (2008)."""
    idx = pd.read_parquet(PROCESSED_DIR / "indice_diario.parquet")
    ibov = idx[idx["serie"] == "IBOV"].set_index("data")["fechamento"]
    assert ibov.loc["2026-10-26"] == pytest.approx(176_608.23, abs=0.01)
    assert ibov.pct_change().loc["2026-10-26"] == pytest.approx(-0.1388, abs=0.0005)
    from analysis.returns_analysis import annual_table

    years = annual_table(ibov)
    assert int(years.loc[years["retorno"].idxmin(), "ano"]) == 2008
