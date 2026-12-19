"""Formatação numérica e de datas no padrão brasileiro."""
from __future__ import annotations

import math
from datetime import date, datetime

import pandas as pd


def _br(num_str: str) -> str:
    return num_str.replace(",", "§").replace(".", ",").replace("§", ".")


def _bad(x) -> bool:
    return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) or pd.isna(x)


def num(x, dec: int = 2) -> str:
    return "—" if _bad(x) else _br(f"{x:,.{dec}f}")


def pct(x, dec: int = 1, sign: bool = False) -> str:
    if _bad(x):
        return "—"
    s = f"{x * 100:+,.{dec}f}" if sign else f"{x * 100:,.{dec}f}"
    return _br(s) + "%"


def brl(x, dec: int = 2) -> str:
    return "—" if _bad(x) else "R$ " + num(x, dec)


def compact_brl(x) -> str:
    if _bad(x):
        return "—"
    for div, suf in ((1e12, "tri"), (1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
        if abs(x) >= div:
            return f"R$ {num(x / div, 1)} {suf}"
    return brl(x)


def pts(x) -> str:
    return num(x, 0)


def dt(x) -> str:
    if _bad(x):
        return "—"
    if isinstance(x, (pd.Timestamp, datetime, date)):
        return x.strftime("%d/%m/%Y")
    return pd.Timestamp(x).strftime("%d/%m/%Y")


def arrow(x) -> str:
    if _bad(x):
        return ""
    return "▲" if x > 0 else ("▼" if x < 0 else "■")


def tone(x, invert: bool = False) -> str:
    if _bad(x) or x == 0:
        return "neu"
    good = x > 0 if not invert else x < 0
    return "pos" if good else "neg"


def months(pregoes) -> str:
    if _bad(pregoes):
        return "—"
    m = pregoes / 21
    return f"{num(m, 0)} meses" if m < 24 else f"{num(m / 12, 1)} anos"
