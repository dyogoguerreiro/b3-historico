"""VALIDATE: regras de integridade. Falha alta → o pipeline para (não carrega no Supabase)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR


@dataclass
class Check:
    nome: str
    ok: bool
    detalhe: str
    critico: bool = True


def _unique(df: pd.DataFrame, keys: list[str], name: str) -> Check:
    dup = int(df.duplicated(keys).sum())
    return Check(f"{name}: chave única {keys}", dup == 0, f"{dup} duplicados")


def _no_nulls(df: pd.DataFrame, cols: list[str], name: str) -> Check:
    n = int(df[cols].isna().sum().sum())
    return Check(f"{name}: sem nulos em {cols}", n == 0, f"{n} nulos")


def ibov_vs_yahoo(ibov: pd.DataFrame) -> Check:
    y = pd.read_parquet(RAW_DIR / "bvsp_yahoo.parquet")
    y["data"] = pd.to_datetime(y["data"])
    m = ibov.merge(y, on="data", suffixes=("", "_y"))
    ratio = (m["fechamento_y"] / m["fechamento"]).median()
    corr = m["fechamento"].pct_change().corr(m["fechamento_y"].pct_change())
    ok = bool(abs(ratio - 1) < 0.005 and corr > 0.99)
    return Check("IBOV B3 x Yahoo (conferência)", ok, f"{len(m)} dias comuns, razão mediana {ratio:.4f}, correlação dos retornos {corr:.4f}")


def run(out: dict[str, pd.DataFrame]) -> list[Check]:
    idx = out["indice_diario"]
    ibov = idx[idx["serie"] == "IBOV"]
    checks = [
        _unique(idx, ["serie", "data"], "indice_diario"),
        _no_nulls(idx, ["fechamento"], "indice_diario"),
        Check("indice_diario: preços positivos", bool((idx["fechamento"] > 0).all()), "fechamento > 0"),
        Check("IBOV cobre 1994-07 até o último pregão", ibov["data"].min() <= pd.Timestamp("1994-07-05"), f"{ibov['data'].min().date()} → {ibov['data'].max().date()}"),
        Check("IBOV sem quebra de escala residual", bool((ibov["retorno"].dropna().abs() < 0.5).all()), f"máx |retorno| = {ibov['retorno'].abs().max():.2%}"),
        ibov_vs_yahoo(ibov),
        _unique(out["precos_diario"], ["ticker", "data"], "precos_diario"),
        _no_nulls(out["precos_diario"], ["fechamento"], "precos_diario"),
        _unique(out["retorno_mensal"], ["ticker", "mes"], "retorno_mensal"),
        _unique(out["ativos"], ["ticker"], "ativos"),
        _unique(out["macro_diario"], ["data"], "macro_diario"),
        Check("CDI diário plausível (0 a 1% a.d.)", bool(out["macro_diario"]["cdi_dia"].between(0, 0.01).all()), "faixa"),
        Check("Datas não futuras", bool(idx["data"].max() <= pd.Timestamp(datetime.now().date())), str(idx["data"].max().date())),
        Check(
            "Retornos finitos",
            bool(np.isfinite(out["precos_diario"]["retorno"].dropna()).all()),
            "sem inf",
        ),
    ]
    sus = out["saltos_suspeitos"]
    checks.append(Check("Saltos suspeitos registrados (informativo)", True, f"{len(sus)} retornos excluídos em {sus['ticker'].nunique()} ativos", critico=False))

    report = {
        "executado_em": datetime.now().isoformat(timespec="seconds"),
        "aprovado": all(c.ok for c in checks if c.critico),
        "checks": [asdict(c) for c in checks],
        "linhas": {k: int(len(v)) for k, v in out.items()},
    }
    (PROCESSED_DIR / "_validacao.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return checks
