"""Yahoo Finance ^BVSP — usado SOMENTE para conferência da série oficial da B3."""
from __future__ import annotations

import pandas as pd

from etl.sources.http import get_json

URL = "https://query1.finance.yahoo.com/v8/finance/chart/%5EBVSP"


def fetch_bvsp() -> pd.DataFrame:
    payload = get_json(URL, params={"period1": 0, "period2": 9_999_999_999, "interval": "1d"})
    res = payload["chart"]["result"][0]
    ts = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("America/Sao_Paulo")
    df = pd.DataFrame({"data": ts.tz_localize(None).normalize(), "fechamento": res["indicators"]["quote"][0]["close"]})
    return df.dropna().drop_duplicates("data", keep="last").reset_index(drop=True)
