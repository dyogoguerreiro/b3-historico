"""Gráficos Plotly reutilizáveis no template `financial_dark`.

Regras: cores semânticas fixas, título à esquerda + subtítulo com a pergunta analítica,
grid só horizontal, hover unificado com números/datas no padrão brasileiro.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy import stats

from components import theme  # noqa: F401  (registra o template)
from components.theme import CATEGORICAL, COLORS, DIVERGING, PHASE_COLORS, PHASE_SOLID, SERIES_COLORS

DATE_HOVER = "%d/%m/%Y"
CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"], "locale": "pt-BR"}


def _title(title: str, subtitle: str = "") -> dict:
    sub = f"<br><span style='font-size:12px;color:{COLORS['muted']};font-weight:400'>{subtitle}</span>" if subtitle else ""
    return dict(text=f"<b style='font-weight:600'>{title}</b>{sub}", x=0, xanchor="left", y=0.97, yanchor="top")


def finish(fig: go.Figure, title: str = "", subtitle: str = "", height: int = 380, legend: bool | None = None) -> go.Figure:
    top = 78 if subtitle else (55 if title else 20)
    fig.update_layout(title=_title(title, subtitle) if title else None, height=height, margin=dict(l=48, r=20, t=top, b=40))
    if legend is not None:
        fig.update_layout(showlegend=legend)
    fig.update_layout(legend=dict(y=1.0 if subtitle else 1.02, yanchor="bottom"))
    if subtitle:
        fig.update_layout(legend=dict(y=1.0, x=1, xanchor="right"))
    return fig


def log_ticks(lo: float, hi: float) -> list[float]:
    """Marcas 1-2-5 para eixo logarítmico (evita a poluição de marcas menores)."""
    if lo <= 0 or hi <= 0:
        return []
    out = []
    for e in range(int(np.floor(np.log10(lo))) - 1, int(np.ceil(np.log10(hi))) + 1):
        for m in (1, 2, 5):
            v = m * 10 ** e
            if lo * 0.9 <= v <= hi * 1.1:
                out.append(v)
    return out


# ------------------------------------------------------------------ séries temporais
def line_chart(
    series: dict[str, pd.Series],
    title: str,
    subtitle: str = "",
    log: bool = False,
    yfmt: str = ",.0f",
    ysuffix: str = "",
    height: int = 430,
    area_first: bool = True,
    colors: dict[str, str] | None = None,
) -> go.Figure:
    fig = go.Figure()
    for i, (name, s) in enumerate(series.items()):
        color = (colors or {}).get(name) or SERIES_COLORS.get(name) or CATEGORICAL[i % len(CATEGORICAL)]
        fill = "tozeroy" if (area_first and i == 0 and len(series) == 1 and not log) else None
        fig.add_trace(
            go.Scatter(
                x=s.index,
                y=s.values,
                name=name,
                mode="lines",
                line=dict(color=color, width=1.8 if i == 0 else 1.4),
                fill=fill,
                fillcolor="rgba(59,130,246,0.06)" if fill else None,
                hovertemplate=f"%{{y:{yfmt}}}{ysuffix}<extra>{name}</extra>",
            )
        )
    fig.update_xaxes(hoverformat=DATE_HOVER)
    fig.update_yaxes(type="log" if log else "linear", tickformat=yfmt, ticksuffix=ysuffix)
    if log:
        lo = min(float(s.dropna().min()) for s in series.values() if len(s.dropna()))
        hi = max(float(s.dropna().max()) for s in series.values() if len(s.dropna()))
        fig.update_yaxes(tickvals=log_ticks(lo, hi), minor=dict(showgrid=False))
    if not log and len(series) == 1:
        s = next(iter(series.values())).dropna()
        if len(s):
            pad = (s.max() - s.min()) * 0.05
            fig.update_yaxes(range=[max(0, s.min() - pad) if s.min() >= 0 else s.min() - pad, s.max() + pad])
    return finish(fig, title, subtitle, height, legend=len(series) > 1)


def add_bands(fig: go.Figure, bands: pd.DataFrame, label_col: str = "fase", colors: dict | None = None, row=None, col=None, annotate: bool = False) -> go.Figure:
    colors = colors or PHASE_COLORS
    for _, b in bands.iterrows():
        kw = dict(row=row, col=col) if row else {}
        fig.add_vrect(
            x0=b["inicio"], x1=b["fim"], fillcolor=colors.get(b[label_col], "rgba(148,163,184,0.08)"),
            line_width=0, layer="below", **kw,
        )
        if annotate:
            fig.add_annotation(x=b["inicio"], y=1, yref="paper", text=str(b.get("rotulo", b[label_col])), showarrow=False,
                               xanchor="left", yanchor="bottom", font=dict(size=10, color=COLORS["muted"]))
    return fig


def add_event_markers(fig: go.Figure, events: pd.DataFrame, highlight: str | None = None) -> go.Figure:
    for _, e in events.iterrows():
        on = highlight is not None and e["id"] == highlight
        fig.add_vrect(
            x0=e["inicio"], x1=max(pd.Timestamp(e["fim"]), pd.Timestamp(e["inicio"]) + pd.Timedelta(days=12)),
            fillcolor="rgba(245,158,11,0.28)" if on else "rgba(245,158,11,0.09)", line_width=0, layer="below",
        )
        if on:
            fig.add_annotation(x=e["inicio"], y=1, yref="paper", text=e["nome"], showarrow=False, xanchor="left", yanchor="bottom",
                               font=dict(size=11, color=COLORS["warning"]))
    return fig


def legend_patches(fig: go.Figure, labels: list[str]) -> go.Figure:
    """Entradas de legenda para faixas (vrect não aparece na legenda)."""
    for lab in labels:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=lab,
                                 marker=dict(symbol="square", size=11, color=PHASE_SOLID.get(lab, COLORS["muted"]), opacity=0.55),
                                 hoverinfo="skip"))
    fig.update_layout(showlegend=True)
    return fig


def _label_margin(labels) -> int:
    n = max((len(str(x)) for x in labels), default=8)
    return int(min(380, max(70, n * 6.6 + 16)))


# ------------------------------------------------------------------ barras
def diverging_bars(labels, values, title: str, subtitle: str = "", height: int = 380, horizontal: bool = False, text_fmt=None) -> go.Figure:
    values = np.asarray(values, dtype=float)
    colors = np.where(values >= 0, COLORS["positive"], COLORS["negative"])
    text = [text_fmt(v) for v in values] if text_fmt else None
    if horizontal:
        bar = go.Bar(y=labels, x=values, orientation="h", marker_color=colors, text=text, textposition="outside",
                     cliponaxis=False, textfont=dict(family=theme.FONT_MONO, size=11, color=COLORS["text"]),
                     hovertemplate="%{y}: %{x:+.1%}<extra></extra>")
    else:
        bar = go.Bar(x=labels, y=values, marker_color=colors, text=text, textposition="outside", cliponaxis=False,
                     textfont=dict(family=theme.FONT_MONO, size=10, color=COLORS["muted"]),
                     hovertemplate="%{x}: %{y:+.1%}<extra></extra>")
    fig = go.Figure(bar)
    fig.update_traces(marker_line_width=0)
    if horizontal:
        lo, hi = float(np.nanmin(values)), float(np.nanmax(values))
        pad = (hi - lo) * 0.18
        fig.update_xaxes(tickformat=".0%", showgrid=True, gridcolor=COLORS["grid"], zeroline=True, zerolinecolor=COLORS["border_strong"],
                         range=[min(lo, 0) - pad, max(hi, 0) + pad])
        fig.update_yaxes(showgrid=False, autorange="reversed", type="category", tickfont=dict(size=11.5, color=COLORS["text"]))
        fig.update_layout(hovermode="closest")
        fig = finish(fig, title, subtitle, height, legend=False)
        fig.update_layout(margin=dict(l=_label_margin(labels)))
        return fig
    else:
        fig.update_yaxes(tickformat=".0%", zeroline=True, zerolinecolor=COLORS["border_strong"])
        fig.update_layout(hovermode="closest", bargap=0.25)
    return finish(fig, title, subtitle, height, legend=False)


def ranking_bars(labels, values, title: str, subtitle: str = "", positive: bool = True, height: int = 360, text_fmt=None) -> go.Figure:
    color = COLORS["positive"] if positive else COLORS["negative"]
    text = [text_fmt(v) for v in values] if text_fmt else None
    fig = go.Figure(
        go.Bar(y=list(labels), x=list(values), orientation="h", marker=dict(color=color, line_width=0), text=text,
               textposition="outside", cliponaxis=False, textfont=dict(family=theme.FONT_MONO, size=11, color=COLORS["text"]),
               hovertemplate="%{y}<br>%{x:+.1%}<extra></extra>")
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, type="category", tickfont=dict(family=theme.FONT_MONO, size=11))
    vals = [float(v) for v in values]
    rng = [0, max(vals) * 1.28] if positive else [min(vals) * 1.28, 0]
    fig.update_xaxes(showgrid=True, gridcolor=COLORS["grid"], tickformat=".0%", showticklabels=False, range=rng)
    fig.update_layout(hovermode="closest", bargap=0.35)
    fig = finish(fig, title, subtitle, height, legend=False)
    fig.update_layout(margin=dict(l=_label_margin(labels), r=60))
    return fig


def grouped_bars(categories: list[str], groups: dict[str, list[float]], title: str, subtitle: str = "", height: int = 360) -> go.Figure:
    fig = go.Figure()
    palette = [COLORS["muted"], COLORS["negative"], COLORS["positive"], COLORS["accent"]]
    single = len(groups) == 1
    for i, (name, vals) in enumerate(groups.items()):
        color = [COLORS["positive"] if v >= 0 else COLORS["negative"] for v in vals] if single else palette[i % len(palette)]
        fig.add_trace(go.Bar(name=name, x=categories, y=vals, marker=dict(color=color, line_width=0),
                             text=[f"{v:+.1%}".replace(".", ",") if v == v else "" for v in vals], textposition="outside",
                             cliponaxis=False, textfont=dict(family=theme.FONT_MONO, size=10, color=COLORS["muted"]),
                             hovertemplate=f"{name}: %{{y:+.1%}}<extra></extra>"))
    fig.update_yaxes(tickformat=".0%", zeroline=True, zerolinecolor=COLORS["border_strong"])
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08, hovermode="x unified")
    return finish(fig, title, subtitle, height, legend=not single)


# ------------------------------------------------------------------ heatmaps
def returns_heatmap(mat: pd.DataFrame, title: str, subtitle: str = "", height: int | None = None) -> go.Figure:
    z = mat.to_numpy(dtype=float)
    lim = float(np.nanpercentile(np.abs(z[:, :-1]), 97)) if np.isfinite(z).any() else 0.1
    zc = np.clip(z, -lim * 3, lim * 3)
    zc[:, -1] = np.clip(z[:, -1] / 3, -lim, lim)  # coluna anual em escala comparável
    zc[:, :-1] = np.clip(z[:, :-1], -lim, lim)
    text = [[("" if np.isnan(v) else f"{v * 100:+.1f}".replace(".", ",")) for v in row] for row in z]
    fig = go.Figure(
        go.Heatmap(
            z=zc, x=list(mat.columns), y=[str(i) for i in mat.index], text=text, texttemplate="%{text}",
            textfont=dict(family=theme.FONT_MONO, size=10, color="#E2E8F0"), colorscale=DIVERGING, zmid=0, zmin=-lim, zmax=lim,
            showscale=False, xgap=2, ygap=2, customdata=z * 100,
            hovertemplate="%{y} · %{x}<br>Retorno: %{customdata:+.2f}%<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, type="category", tickfont=dict(family=theme.FONT_MONO, size=11))
    fig.update_xaxes(side="top", showgrid=False, tickfont=dict(size=11))
    fig.update_layout(hovermode="closest")
    fig.add_vline(x=11.5, line=dict(color=COLORS["bg_primary"], width=4))
    return finish(fig, title, subtitle, height or max(420, 22 * len(mat) + 100), legend=False)


def correlation_heatmap(corr: pd.DataFrame, title: str, subtitle: str = "", height: int = 460) -> go.Figure:
    c = corr.copy()
    mask = np.triu(np.ones_like(c, dtype=bool), k=1)
    z = c.to_numpy(dtype=float, copy=True)
    z[mask] = np.nan
    text = [["" if np.isnan(v) else f"{v:.2f}".replace(".", ",") for v in row] for row in z]
    fig = go.Figure(
        go.Heatmap(z=z, x=list(c.columns), y=list(c.index), text=text, texttemplate="%{text}" if len(c) <= 14 else None,
                   textfont=dict(family=theme.FONT_MONO, size=10), colorscale=DIVERGING, zmin=-1, zmax=1, zmid=0, xgap=2, ygap=2,
                   colorbar=dict(thickness=8, len=0.7, tickfont=dict(family=theme.FONT_MONO, size=10, color=COLORS["muted"]), outlinewidth=0),
                   hovertemplate="%{y} × %{x}<br>ρ = %{z:.2f}<extra></extra>")
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(family=theme.FONT_MONO, size=10))
    fig.update_xaxes(showgrid=False, tickfont=dict(family=theme.FONT_MONO, size=10), tickangle=-45)
    fig.update_layout(hovermode="closest")
    return finish(fig, title, subtitle, height, legend=False)


# ------------------------------------------------------------------ risco
def vol_underwater(vol: pd.DataFrame, dd: pd.Series, title: str, subtitle: str = "", height: int = 560) -> go.Figure:
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.55, 0.45])
    vol_colors = {"vol_30d": COLORS["accent_2"], "vol_90d": COLORS["accent"], "vol_252d": COLORS["warning"]}
    for col in vol.columns:
        fig.add_trace(go.Scatter(x=vol.index, y=vol[col], name=f"Vol. {col.split('_')[1].replace('d', '')} pregões", mode="lines",
                                 line=dict(width=1.3, color=vol_colors.get(col)), hovertemplate="%{y:.1%}"), row=1, col=1)
    fig.add_trace(go.Scatter(x=dd.index, y=dd.values, name="Drawdown", mode="lines", fill="tozeroy",
                             line=dict(color=COLORS["negative"], width=1), fillcolor="rgba(239,68,68,0.18)",
                             hovertemplate="%{y:.1%}"), row=2, col=1)
    fig.update_yaxes(tickformat=".0%", row=1, col=1, title_text="Volatilidade anualizada", showgrid=True, gridcolor=COLORS["grid"])
    fig.update_yaxes(tickformat=".0%", row=2, col=1, title_text="Drawdown", showgrid=True, gridcolor=COLORS["grid"])
    fig.update_xaxes(hoverformat=DATE_HOVER)
    return finish(fig, title, subtitle, height)


def histogram_kde(returns: pd.Series, var95: float, var99: float, title: str, subtitle: str = "", height: int = 380) -> go.Figure:
    r = returns.dropna()
    lo, hi = np.percentile(r, [0.2, 99.8])
    clipped = r[(r >= lo) & (r <= hi)]
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=clipped, nbinsx=90, histnorm="probability density", name="Retornos diários",
                               marker=dict(color="rgba(59,130,246,0.45)", line=dict(width=0)),
                               hovertemplate="Faixa %{x:.2%}<br>Densidade %{y:.1f}<extra></extra>"))
    xs = np.linspace(lo, hi, 300)
    kde = stats.gaussian_kde(r)(xs)
    fig.add_trace(go.Scatter(x=xs, y=kde, mode="lines", name="Densidade (KDE)", line=dict(color=COLORS["accent_2"], width=1.8), hoverinfo="skip"))
    normal = stats.norm.pdf(xs, r.mean(), r.std())
    fig.add_trace(go.Scatter(x=xs, y=normal, mode="lines", name="Normal (mesma média e σ)", line=dict(color=COLORS["muted"], width=1, dash="dot"), hoverinfo="skip"))
    for (x, label, color), yy in zip(((r.mean(), "Média", COLORS["text"]), (var95, "VaR 95%", COLORS["warning"]), (var99, "VaR 99%", COLORS["negative"])), (1, 1, 0.9)):
        fig.add_vline(x=x, line=dict(color=color, width=1.2, dash="dash"))
        fig.add_annotation(x=x, y=yy, yref="paper", text=f"{label} {x * 100:+.2f}%".replace(".", ","), showarrow=False,
                           xanchor="right" if x < 0 else "left", yanchor="top", font=dict(size=10, color=color, family=theme.FONT_MONO))
    fig.update_xaxes(tickformat=".0%")
    fig.update_yaxes(showticklabels=False)
    fig.update_layout(hovermode="closest", bargap=0.02)
    fig = finish(fig, title, subtitle, height)
    fig.update_layout(legend=dict(orientation="h", y=-0.12, yanchor="top", x=0, xanchor="left"), margin=dict(b=60))
    return fig


def risk_return_scatter(df: pd.DataFrame, title: str, subtitle: str = "", height: int = 460, ref: tuple[float, float] | None = None) -> go.Figure:
    """df: ticker, vol_anual, cagr, sharpe, size (opcional)."""
    size = df.get("size", pd.Series(1, index=df.index)).astype(float)
    size = 8 + 22 * (size - size.min()) / ((size.max() - size.min()) or 1)
    colors = np.where(df["cagr"] >= 0, COLORS["positive"], COLORS["negative"])
    fig = go.Figure(
        go.Scatter(
            x=df["vol_anual"], y=df["cagr"], mode="markers+text", text=df["ticker"], textposition="top center",
            textfont=dict(family=theme.FONT_MONO, size=10, color=COLORS["muted"]),
            marker=dict(size=size, color=colors, opacity=0.75, line=dict(width=1, color=COLORS["bg_primary"])),
            customdata=np.stack([df["sharpe"].fillna(np.nan)], axis=-1),
            hovertemplate="<b>%{text}</b><br>Vol.: %{x:.1%}<br>CAGR: %{y:+.1%}<br>Sharpe: %{customdata[0]:.2f}<extra></extra>",
        )
    )
    xm, ym = (ref if ref else (float(df["vol_anual"].median()), float(df["cagr"].median())))
    fig.add_vline(x=xm, line=dict(color=COLORS["border_strong"], dash="dot", width=1))
    fig.add_hline(y=ym, line=dict(color=COLORS["border_strong"], dash="dot", width=1))
    for x, y, t, xa, ya in ((1, 1, "Mais retorno · mais risco", "right", "top"), (0, 1, "Mais retorno · menos risco", "left", "top"),
                            (1, 0, "Menos retorno · mais risco", "right", "bottom"), (0, 0, "Menos retorno · menos risco", "left", "bottom")):
        fig.add_annotation(x=x, y=y, xref="paper", yref="paper", text=t, showarrow=False, xanchor=xa, yanchor=ya,
                           font=dict(size=10, color=COLORS["faint"]))
    fig.update_xaxes(tickformat=".0%", title_text="Volatilidade anualizada", showgrid=True, gridcolor=COLORS["grid"])
    fig.update_yaxes(tickformat=".0%", title_text="CAGR (retorno anual composto)")
    fig.update_layout(hovermode="closest")
    return finish(fig, title, subtitle, height, legend=False)


# ------------------------------------------------------------------ comparação / ciclos
def base100_chart(curves: dict[str, pd.Series], title: str, subtitle: str = "", xlabel: str = "Pregões desde t=0", height: int = 430,
                  markers: list[dict] | None = None, colors: dict | None = None) -> go.Figure:
    fig = go.Figure()
    for i, (name, s) in enumerate(curves.items()):
        color = (colors or {}).get(name) or SERIES_COLORS.get(name) or CATEGORICAL[i % len(CATEGORICAL)]
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines", line=dict(width=1.7, color=color),
                                 hovertemplate=f"%{{y:,.1f}}<extra>{name}</extra>"))
    fig.add_hline(y=100, line=dict(color=COLORS["border_strong"], width=1, dash="dot"))
    for m in markers or []:
        fig.add_trace(go.Scatter(x=[m["x"]], y=[m["y"]], mode="markers+text", text=[m["text"]], textposition=m.get("pos", "top center"),
                                 marker=dict(size=9, color=m.get("color", COLORS["warning"]), symbol=m.get("symbol", "diamond")),
                                 textfont=dict(size=10, color=m.get("color", COLORS["warning"]), family=theme.FONT_MONO),
                                 showlegend=False, hoverinfo="skip"))
    fig.update_xaxes(title_text=xlabel, zeroline=True, zerolinecolor=COLORS["border_strong"])
    fig.update_yaxes(title_text="Base 100")
    return finish(fig, title, subtitle, height)


def phase_timeline(phases: pd.DataFrame, title: str, subtitle: str = "", height: int = 300) -> go.Figure:
    fig = go.Figure()
    order = [f for f in ["Bull", "Bear", "Recuperação", "Consolidação", "Alta volatilidade"] if f in set(phases["fase"])]
    for f in order:
        sub = phases[phases["fase"] == f]
        fig.add_trace(go.Bar(
            y=[f] * len(sub), x=(sub["fim"] - sub["inicio"]).dt.days * 86_400_000, base=sub["inicio"], orientation="h",
            name=f, marker=dict(color=PHASE_SOLID[f], opacity=0.75, line_width=0),
            customdata=np.stack([sub["inicio"].dt.strftime("%d/%m/%Y"), sub["fim"].dt.strftime("%d/%m/%Y"), sub["pregoes"],
                                 sub.get("retorno", pd.Series(np.nan, index=sub.index)).fillna(np.nan)], axis=-1),
            hovertemplate="<b>%{y}</b><br>%{customdata[0]} → %{customdata[1]}<br>%{customdata[2]} pregões<br>Retorno: %{customdata[3]:+.1%}<extra></extra>",
        ))
    fig.update_xaxes(type="date", showgrid=True, gridcolor=COLORS["grid"])
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=order[::-1])
    fig.update_layout(barmode="overlay", hovermode="closest", bargap=0.35)
    fig = finish(fig, title, subtitle, height, legend=False)
    fig.update_layout(margin=dict(l=_label_margin(order)))
    fig.update_yaxes(tickfont=dict(family=theme.FONT_UI, size=11.5, color=COLORS["text"]))
    return fig
