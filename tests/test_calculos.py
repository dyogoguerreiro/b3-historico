"""Testes dos cálculos financeiros com casos de resultado conhecido."""
import numpy as np
import pandas as pd
import pytest

from analysis import crisis_analysis as ca
from analysis import drawdown_analysis as dda
from analysis import market_analysis as ma
from analysis import market_cycles as mc
from analysis import returns_analysis as ra
from analysis import volatility_analysis as va


def series(values, start="2020-01-01", freq="B"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq=freq), dtype=float)


# ---------------------------------------------------------------- retornos
def test_daily_returns():
    r = ra.daily_returns(series([100, 110, 99]))
    assert r.round(6).tolist() == [0.1, -0.1]


def test_total_return_and_cagr_doubling_in_one_year():
    s = pd.Series([100.0, 200.0], index=pd.to_datetime(["2020-01-01", "2020-12-31"]))
    assert ra.total_return(s) == pytest.approx(1.0)
    # 365 dias / 365,25 → CAGR levemente acima de 100%
    assert ra.cagr(s) == pytest.approx(2 ** (365.25 / 365) - 1, rel=1e-9)


def test_period_returns_annual_uses_last_close():
    idx = pd.to_datetime(["2019-12-30", "2019-12-31", "2020-06-30", "2020-12-31", "2021-12-31"])
    s = pd.Series([90, 100, 130, 120, 150], index=idx, dtype=float)
    y = ra.period_returns(s, "YE")
    assert y.round(4).tolist() == [round(100 / 90 - 1, 4), 0.2, 0.25]


def test_monthly_matrix_has_annual_column():
    s = series(np.linspace(100, 200, 600))
    m = ra.monthly_matrix(s)
    assert list(m.columns)[-1] == "Ano" and len(m.columns) == 13


def test_streaks():
    r = pd.Series([0.01, 0.02, -0.01, -0.02, -0.03, 0.01], index=pd.date_range("2020-01-01", periods=6))
    st = ra.streaks(r)
    assert st["periodos"].tolist() == [2, 3, 1]
    longest_down = ra.longest_streak(r, "baixa")
    assert longest_down["periodos"] == 3
    assert longest_down["retorno"] == pytest.approx(0.99 * 0.98 * 0.97 - 1)


def test_rolling_window_extremes_do_not_overlap():
    s = series(np.r_[np.linspace(100, 200, 300), np.linspace(200, 100, 300)])
    top = ra.rolling_window_extremes(s, window=100, n=3, best=True)
    ends = top["fim"].sort_values().tolist()
    pos = {d: i for i, d in enumerate(s.index)}
    assert all(pos[b] - pos[a] >= 100 for a, b in zip(ends, ends[1:]))


# ---------------------------------------------------------------- drawdown
def test_drawdown_and_max_drawdown():
    s = series([100, 120, 90, 130, 117])
    dd = dda.drawdown(s)
    assert dd.round(4).tolist() == [0, 0, -0.25, 0, -0.1]
    assert dda.max_drawdown(s) == pytest.approx(-0.25)


def test_drawdown_episodes_with_recovery():
    s = series([100, 120, 90, 100, 121, 108])
    ep = dda.drawdown_episodes(s, 0.10)
    assert len(ep) == 2
    first = ep.iloc[0]
    assert first["profundidade"] == pytest.approx(-0.25)
    assert first["recuperado"] and first["pregoes_ate_fundo"] == 1 and first["pregoes_recuperacao"] == 2
    assert not ep.iloc[1]["recuperado"]  # queda final de ~10,7% ainda em aberto
    assert dda.classify_decline(-0.15) == "Correção (10–20%)"


# ---------------------------------------------------------------- risco
def test_annualized_vol_of_constant_returns_is_zero():
    assert va.annualized_vol(pd.Series([0.01] * 50)) == pytest.approx(0.0)


def test_sharpe_matches_manual_formula():
    rng = np.random.default_rng(0)
    r = pd.Series(rng.normal(0.001, 0.01, 500), index=pd.date_range("2020-01-01", periods=500, freq="B"))
    rf = pd.Series(0.0002, index=r.index)
    ex = r - rf
    assert va.sharpe(r, rf) == pytest.approx(ex.mean() / ex.std(ddof=1) * np.sqrt(252))


def test_var_cvar_historical():
    r = pd.Series(np.arange(-50, 50) / 1000)  # -5% a +4,9%
    var, cvar = va.var_cvar(r, 0.95)
    assert var == pytest.approx(np.quantile(r, 0.05))
    assert cvar <= var


def test_moments_of_normal_sample():
    rng = np.random.default_rng(1)
    m = va.moments(pd.Series(rng.normal(0, 1, 20000)))
    assert abs(m["assimetria"]) < 0.1 and abs(m["curtose_excesso"]) < 0.15


# ---------------------------------------------------------------- ciclos
def test_bull_bear_20pct_rule():
    up1 = np.linspace(100, 150, 50)
    down = np.linspace(150, 105, 50)  # -30%
    up2 = np.linspace(105, 140, 50)  # +33%
    s = series(np.r_[up1, down, up2])
    ph = mc.bull_bear_phases(s, 0.20)
    assert ph["fase"].tolist() == ["Bull", "Bear", "Bull"]
    assert ph.iloc[1]["retorno"] == pytest.approx(105 / 150 - 1)
    assert ph.iloc[-1]["em_andamento"]


def test_consolidation_detected_in_flat_series():
    s = series(100 + np.sin(np.arange(300) / 5))  # oscila ±1%
    cons = mc.consolidation_phases(s, window=126)
    assert not cons.empty and cons["pregoes"].sum() >= 126


# ---------------------------------------------------------------- crises
def test_event_metrics_peak_trough_recovery():
    vals = np.r_[np.full(130, 100.0), np.linspace(100, 60, 20), np.linspace(60, 110, 60), np.full(260, 110.0)]
    s = series(vals)
    ini = s.index[130]
    m = ca.event_metrics(s, ini, s.index[149])
    assert m["queda_max"] == pytest.approx(-0.40)
    assert m["recuperado"]
    assert m["fundo_data"] == s.index[149]


# ---------------------------------------------------------------- mercado
def test_cagr_cdi_constant_rate():
    idx = pd.bdate_range("2020-01-01", "2021-01-01")
    cdi = pd.Series(0.0004, index=idx)
    expected = (1.0004 ** (len(idx) - 1)) ** (365.25 / (idx[-1] - idx[0]).days) - 1
    assert ma.cagr_cdi(cdi, idx) == pytest.approx(expected)


def test_fact_sheet_keys():
    fs = ma.fact_sheet(series(np.linspace(100, 150, 600)))
    for k in ("retorno_total", "cagr", "vol_anual", "max_drawdown", "pct_meses_positivos"):
        assert k in fs
    assert fs["max_drawdown"] == pytest.approx(0.0)
