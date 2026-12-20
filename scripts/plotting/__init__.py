"""Publication-grade figure generation package styled after ChenLiu-1996/figures4papers."""

from .constants import DEFAULT_COLORS, PALETTE, VM_ORDER
from .style import (
    FigureStyle,
    annotate_bars,
    apply_publication_style,
    create_subplots,
    finalize_figure,
    make_grouped_bar,
    make_heatmap,
    make_scatter,
    make_trend,
)

__all__ = [
    "DEFAULT_COLORS",
    "FigureStyle",
    "PALETTE",
    "VM_ORDER",
    "annotate_bars",
    "apply_publication_style",
    "create_subplots",
    "finalize_figure",
    "make_grouped_bar",
    "make_heatmap",
    "make_scatter",
    "make_trend",
]
