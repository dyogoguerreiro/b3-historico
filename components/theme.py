"""Design tokens (cores, fontes) e template Plotly global `financial_dark`."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

from config.settings import ASSETS_DIR

COLORS = {
    "bg_primary": "#0B0E14",
    "bg_surface": "#131822",
    "bg_elevated": "#181F2C",
    "border": "#1E2636",
    "border_strong": "#2D3748",
    "text": "#F1F5F9",
    "muted": "#94A3B8",
    "faint": "#64748B",
    "positive": "#10B981",
    "positive_bg": "rgba(16, 185, 129, 0.12)",
    "negative": "#EF4444",
    "negative_bg": "rgba(239, 68, 68, 0.12)",
    "accent": "#3B82F6",
    "accent_2": "#06B6D4",
    "warning": "#F59E0B",
    "grid": "rgba(148, 163, 184, 0.08)",
}

# Cores semânticas fixas por série (nunca aleatórias)
SERIES_COLORS = {
    "IBOV": COLORS["accent"],
    "BOVA11": COLORS["accent_2"],
    "PIBB11": "#A78BFA",
    "SMAL11": COLORS["warning"],
    "EQW": COLORS["muted"],
}
# Sequência categórica para comparação de vários ativos/períodos (ordem fixa, contraste validado no fundo escuro)
CATEGORICAL = ["#3B82F6", "#06B6D4", "#F59E0B", "#A78BFA", "#F472B6", "#84CC16", "#FB923C", "#94A3B8"]

PHASE_COLORS = {
    "Bull": "rgba(16, 185, 129, 0.10)",
    "Bear": "rgba(239, 68, 68, 0.12)",
    "Consolidação": "rgba(59, 130, 246, 0.10)",
    "Recuperação": "rgba(6, 182, 212, 0.10)",
    "Alta volatilidade": "rgba(245, 158, 11, 0.14)",
}
PHASE_SOLID = {
    "Bull": COLORS["positive"],
    "Bear": COLORS["negative"],
    "Consolidação": COLORS["accent"],
    "Recuperação": COLORS["accent_2"],
    "Alta volatilidade": COLORS["warning"],
}

# Escala divergente Vermelho–Cinza–Verde (heatmaps de retorno e correlação)
DIVERGING = [
    [0.0, "#B91C1C"],
    [0.25, "#EF4444"],
    [0.45, "#3A2A31"],
    [0.5, "#1E2636"],
    [0.55, "#1E3A33"],
    [0.75, "#10B981"],
    [1.0, "#047857"],
]

FONT_UI = "Inter, -apple-system, Segoe UI, sans-serif"
FONT_MONO = "JetBrains Mono, IBM Plex Mono, Consolas, monospace"


def _register_template() -> None:
    c = COLORS
    axis = dict(
        showgrid=False,
        zeroline=False,
        showline=False,
        ticks="",
        color=c["muted"],
        tickfont=dict(family=FONT_MONO, size=11, color=c["muted"]),
        title=dict(font=dict(family=FONT_UI, size=12, color=c["muted"])),
        linecolor=c["border"],
    )
    tpl = go.layout.Template()
    tpl.layout = go.Layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_UI, size=12, color=c["text"]),
        colorway=CATEGORICAL,
        separators=",.",
        hovermode="x unified",
        hoverlabel=dict(bgcolor=c["bg_elevated"], bordercolor=c["border_strong"], font=dict(family=FONT_MONO, size=12, color=c["text"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=11, color=c["muted"])),
        margin=dict(l=40, r=20, t=55, b=40),
        title=dict(x=0, xanchor="left", font=dict(family=FONT_UI, size=14, color=c["text"])),
        xaxis=axis,
        yaxis={**axis, "showgrid": True, "gridcolor": c["grid"]},
        colorscale=dict(diverging=DIVERGING),
    )
    pio.templates["financial_dark"] = tpl
    pio.templates.default = "financial_dark"


_register_template()


def load_css() -> str:
    return (ASSETS_DIR / "styles" / "theme.css").read_text(encoding="utf-8")
