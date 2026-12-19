"""KPI cards, badges, cabeçalhos e cartões informativos (HTML/CSS).

Todo texto dinâmico passa por html.escape antes de ir para o HTML.
"""
from __future__ import annotations

import html
from dataclasses import dataclass

import numpy as np
import pandas as pd
import streamlit as st

from components import formatting as fmt
from components.theme import COLORS


@dataclass
class KPI:
    label: str
    value: str
    delta: float | None = None  # variação (fração) para a badge
    delta_text: str | None = None  # texto da badge (se None, usa pct(delta))
    context: str = ""
    spark: pd.Series | None = None
    invert: bool = False  # True quando valor menor é melhor (ex.: drawdown)
    small: bool = False
    badge_tone: str | None = None  # força o tom da badge (pos/neg/neu/warn/acc)


def sparkline_svg(values, width: int = 86, height: int = 30, color: str | None = None) -> str:
    v = pd.Series(values).dropna().to_numpy(dtype=float)
    if len(v) < 2:
        return ""
    if len(v) > 120:  # reduz pontos mantendo a forma
        v = v[np.linspace(0, len(v) - 1, 120).astype(int)]
    lo, hi = v.min(), v.max()
    rng = hi - lo or 1.0
    xs = np.linspace(1, width - 1, len(v))
    ys = height - 2 - (v - lo) / rng * (height - 4)
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    color = color or (COLORS["positive"] if v[-1] >= v[0] else COLORS["negative"])
    area = f"1,{height} " + pts + f" {width - 1},{height}"
    return (
        f'<svg class="spark" width="{width}" height="{height}" viewBox="0 0 {width} {height}" aria-hidden="true">'
        f'<polygon points="{area}" fill="{color}" opacity="0.08"/>'
        f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )


def badge(text: str, tone: str = "neu") -> str:
    return f'<span class="badge {tone}">{html.escape(text)}</span>'


def _kpi_html(k: KPI) -> str:
    tone = k.badge_tone or fmt.tone(k.delta, k.invert)
    b = ""
    if k.delta_text is not None or k.delta is not None:
        text = k.delta_text if k.delta_text is not None else f"{fmt.pct(k.delta, 1, sign=True)} {fmt.arrow(k.delta)}"
        b = badge(text, tone)
    spark = sparkline_svg(k.spark) if k.spark is not None else ""
    return (
        f'<div class="kpi">{spark}<div class="label">{html.escape(k.label)}</div>'
        f'<div class="value{" sm" if k.small else ""}">{html.escape(k.value)}</div>'
        f'<div class="foot">{b}<span>{html.escape(k.context)}</span></div></div>'
    )


def kpi_row(kpis: list[KPI]) -> None:
    n = len(kpis)
    st.markdown(
        f'<div class="kpi-grid" style="grid-template-columns: repeat({n}, minmax(0, 1fr));">'
        + "".join(_kpi_html(k) for k in kpis)
        + "</div>",
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str, meta: dict[str, str] | None = None) -> None:
    meta_html = "<br>".join(f"{html.escape(k)} <b>{html.escape(v)}</b>" for k, v in (meta or {}).items())
    st.markdown(
        f'<div class="page-header"><div><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>'
        f'<div class="meta">{meta_html}</div></div>',
        unsafe_allow_html=True,
    )


def section_title(title: str, subtitle: str = "") -> None:
    st.markdown(
        f'<div class="section-title"><h3>{html.escape(title)}</h3><span>{html.escape(subtitle)}</span></div>',
        unsafe_allow_html=True,
    )


def info_card(title: str, body_html: str) -> None:
    """body_html deve ser montado com textos já escapados (use esc())."""
    st.markdown(f'<div class="info-card"><h4>{html.escape(title)}</h4>{body_html}</div>', unsafe_allow_html=True)


def kv_card(title: str, items: dict[str, str]) -> None:
    body = '<div class="kv">' + "".join(f"<span>{html.escape(k)}</span><span>{html.escape(v)}</span>" for k, v in items.items()) + "</div>"
    info_card(title, body)


def note(text_html: str) -> None:
    st.markdown(f'<div class="note">{text_html}</div>', unsafe_allow_html=True)


def esc(text) -> str:
    return html.escape(str(text))
