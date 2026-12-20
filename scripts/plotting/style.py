"""Core figures4papers publication style and reusable Matplotlib helpers.

Implements the contracts from `.agent/skills/figures4papers/scientific-figure-making/`:
`FigureStyle`, `apply_publication_style`, `create_subplots`, `finalize_figure`,
`make_grouped_bar`, `annotate_bars`, `make_trend`, `make_heatmap`, and `make_scatter`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.container import BarContainer
from matplotlib.figure import Figure

from .constants import (
    ANNOTATION_FONT_SIZE,
    BAR_EDGE_COLOR,
    BAR_EDGE_LINEWIDTH,
    BAR_GROUP_WIDTH,
    BAR_LABEL_PADDING,
    COMPACT_AXES_LINEWIDTH,
    COMPACT_FONT_SIZE,
    DEFAULT_COLORS,
    DEFAULT_DPI,
    DEFAULT_EXPORT_FORMATS,
    DEFAULT_FONT_FAMILY,
    DEFAULT_LINE_WIDTH,
    DEFAULT_SAVE_PAD_INCHES,
    DEFAULT_TIGHT_PAD,
    MARKER_SIZE,
    PALETTE,
    SHADOW_ALPHA,
    SUPPORTED_EXPORT_FORMATS,
    VECTOR_SVG_FONTTYPE,
    WHITE_FACECOLOR,
)


@dataclass(frozen=True)
class FigureStyle:
    """Global typography and spine styling parameters matching figures4papers."""

    font_size: int = COMPACT_FONT_SIZE
    axes_linewidth: float = COMPACT_AXES_LINEWIDTH
    use_tex: bool = False
    font_family: tuple[str, ...] = DEFAULT_FONT_FAMILY


def apply_publication_style(style: FigureStyle | None = None) -> None:
    """Configures Matplotlib rcParams to match the figures4papers house style."""
    cfg = style or FigureStyle()
    plt.rcParams.update(
        {
            "font.family": list(cfg.font_family),
            "font.size": cfg.font_size,
            "axes.titlesize": cfg.font_size + 1,
            "axes.labelsize": cfg.font_size,
            "xtick.labelsize": max(cfg.font_size - 2, 10),
            "ytick.labelsize": max(cfg.font_size - 2, 10),
            "legend.fontsize": max(cfg.font_size - 2, 10),
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.linewidth": cfg.axes_linewidth,
            "xtick.major.width": cfg.axes_linewidth * 0.75,
            "ytick.major.width": cfg.axes_linewidth * 0.75,
            "legend.frameon": False,
            "text.usetex": cfg.use_tex,
            "svg.fonttype": VECTOR_SVG_FONTTYPE,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "figure.facecolor": WHITE_FACECOLOR,
            "axes.facecolor": WHITE_FACECOLOR,
            "savefig.facecolor": WHITE_FACECOLOR,
        }
    )


def create_subplots(
    nrows: int = 1,
    ncols: int = 1,
    figsize: tuple[float, float] | None = None,
    **kwargs: object,
) -> tuple[Figure, np.ndarray]:
    """Creates a Matplotlib figure and returns `(fig, flattened_1d_axes)`."""
    fig, raw_axes = plt.subplots(nrows=nrows, ncols=ncols, figsize=figsize, **kwargs)
    axes = np.atleast_1d(raw_axes).ravel()
    return fig, axes


def finalize_figure(
    fig: Figure,
    out_path: str | Path,
    formats: Sequence[str] | None = None,
    dpi: int = DEFAULT_DPI,
    close: bool = True,
    pad: float = DEFAULT_SAVE_PAD_INCHES,
    tight_pad: float = DEFAULT_TIGHT_PAD,
    tight_rect: tuple[float, float, float, float] | None = None,
) -> list[Path]:
    """Applies tight layout and saves `fig` to one or more vector/raster formats."""
    base_path = Path(out_path)
    if formats is None:
        if base_path.suffix:
            target_formats = [base_path.suffix.lstrip(".").lower()]
            stem_path = base_path.with_suffix("")
        else:
            target_formats = list(DEFAULT_EXPORT_FORMATS)
            stem_path = base_path
    else:
        target_formats = [fmt.lstrip(".").lower() for fmt in formats]
        stem_path = base_path.with_suffix("") if base_path.suffix else base_path

    invalid = [fmt for fmt in target_formats if fmt not in SUPPORTED_EXPORT_FORMATS]
    if invalid:
        raise ValueError(
            f"Unsupported figure export format(s) {invalid}; "
            f"expected subset of {sorted(SUPPORTED_EXPORT_FORMATS)}"
        )

    stem_path.parent.mkdir(parents=True, exist_ok=True)
    if tight_rect is not None:
        fig.tight_layout(pad=tight_pad, rect=tight_rect)
    else:
        fig.tight_layout(pad=tight_pad)

    saved_paths: list[Path] = []
    for fmt in target_formats:
        dest = stem_path.with_suffix(f".{fmt}")
        fig.savefig(
            dest,
            dpi=dpi,
            bbox_inches="tight",
            pad_inches=pad,
            facecolor=WHITE_FACECOLOR,
        )
        saved_paths.append(dest)

    if close:
        plt.close(fig)
    return saved_paths


def make_grouped_bar(
    ax: Axes,
    categories: Sequence[str],
    series: Sequence[Sequence[float]],
    labels: Sequence[str],
    ylabel: str = "Value",
    colors: Sequence[str] | None = None,
    hatches: Sequence[str] | None = None,
    annotate: bool = False,
    annotate_fmt: str = "{:.1f}",
) -> list[BarContainer]:
    """Renders print-safe grouped bars with black edges and optional hatching."""
    num_cats = len(categories)
    num_series = len(series)
    if num_cats == 0 or num_series == 0:
        raise ValueError("make_grouped_bar requires non-empty categories and series")
    if len(labels) != num_series:
        raise ValueError("make_grouped_bar: len(labels) must match len(series)")

    arrays = [np.asarray(values, dtype=float) for values in series]
    for arr in arrays:
        if arr.ndim != 1 or len(arr) != num_cats:
            raise ValueError(
                f"make_grouped_bar: each series must be 1D of length {num_cats}"
            )

    palette = list(colors) if colors is not None else list(DEFAULT_COLORS)
    x_positions = np.arange(num_cats, dtype=float)
    bar_width = BAR_GROUP_WIDTH / float(num_series)
    start_offset = -0.5 * BAR_GROUP_WIDTH + 0.5 * bar_width

    containers: list[BarContainer] = []
    for idx, (arr, label) in enumerate(zip(arrays, labels)):
        color = palette[idx % len(palette)]
        hatch = hatches[idx % len(hatches)] if hatches else ""
        offset = start_offset + idx * bar_width
        bars = ax.bar(
            x_positions + offset,
            arr,
            width=bar_width,
            label=label,
            color=color,
            edgecolor=BAR_EDGE_COLOR,
            linewidth=BAR_EDGE_LINEWIDTH,
            hatch=hatch,
        )
        containers.append(bars)
        if annotate:
            annotate_bars(ax, bars, fmt=annotate_fmt)

    ax.set_xticks(x_positions)
    ax.set_xticklabels(list(categories))
    ax.set_ylabel(ylabel)
    return containers


def annotate_bars(
    ax: Axes,
    bars: BarContainer,
    fmt: str = "{:.2f}",
    fontsize: int = ANNOTATION_FONT_SIZE,
    padding: float = BAR_LABEL_PADDING,
) -> None:
    """Places exact numeric values cleanly above each bar in `bars`."""
    for patch in bars:
        height = float(patch.get_height())
        if not np.isfinite(height) or height <= 0.0:
            continue
        ax.annotate(
            fmt.format(height),
            xy=(patch.get_x() + patch.get_width() * 0.5, height),
            xytext=(0.0, padding),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=fontsize,
        )


def make_trend(
    ax: Axes,
    x: Sequence[float],
    y_series: Sequence[Sequence[float]],
    labels: Sequence[str],
    colors: Sequence[str] | None = None,
    y_stds: Sequence[Sequence[float] | None] | None = None,
    linestyles: Sequence[str] | None = None,
    markers: Sequence[str] | None = None,
    ylabel: str | None = None,
    xlabel: str | None = None,
    show_shadow: bool = True,
) -> None:
    """Plots one or more trend curves with optional shaded std-dev bands."""
    x_arr = np.asarray(x, dtype=float)
    if x_arr.ndim != 1 or len(x_arr) == 0:
        raise ValueError("make_trend: x must be a non-empty 1D sequence")
    if len(y_series) != len(labels):
        raise ValueError("make_trend: len(y_series) must match len(labels)")

    palette = list(colors) if colors is not None else list(DEFAULT_COLORS)
    for idx, (raw_y, label) in enumerate(zip(y_series, labels)):
        y_arr = np.asarray(raw_y, dtype=float)
        if y_arr.ndim != 1 or len(y_arr) != len(x_arr):
            raise ValueError(
                f"make_trend: series '{label}' length {len(y_arr)} != len(x) {len(x_arr)}"
            )
        color = palette[idx % len(palette)]
        linestyle = linestyles[idx % len(linestyles)] if linestyles else "-"
        marker = markers[idx % len(markers)] if markers else "o"
        ax.plot(
            x_arr,
            y_arr,
            label=label,
            color=color,
            linestyle=linestyle,
            marker=marker,
            linewidth=DEFAULT_LINE_WIDTH,
            markersize=MARKER_SIZE,
        )
        if show_shadow and y_stds is not None and idx < len(y_stds):
            raw_std = y_stds[idx]
            if raw_std is not None:
                std_arr = np.asarray(raw_std, dtype=float)
                if len(std_arr) == len(x_arr) and np.any(std_arr > 0.0):
                    lower = np.maximum(0.0, y_arr - std_arr)
                    upper = y_arr + std_arr
                    ax.fill_between(x_arr, lower, upper, color=color, alpha=SHADOW_ALPHA)

    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if ylabel is not None:
        ax.set_ylabel(ylabel)


def make_heatmap(
    ax: Axes,
    matrix: Sequence[Sequence[float]],
    x_labels: Sequence[str] | None = None,
    y_labels: Sequence[str] | None = None,
    cmap: str = "magma",
    cbar_label: str | None = None,
    annotate: bool = False,
) -> None:
    """Renders a 2D heatmap with optional tick labels, colorbar, and annotations."""
    arr = np.asarray(matrix, dtype=float)
    if arr.ndim != 2:
        raise ValueError("make_heatmap: matrix must be 2D")
    image = ax.imshow(arr, cmap=cmap, aspect="auto")
    if x_labels is not None:
        ax.set_xticks(np.arange(len(x_labels)))
        ax.set_xticklabels(list(x_labels))
    if y_labels is not None:
        ax.set_yticks(np.arange(len(y_labels)))
        ax.set_yticklabels(list(y_labels))
    if cbar_label is not None:
        cbar = ax.figure.colorbar(image, ax=ax)
        cbar.set_label(cbar_label)
    if annotate:
        rows, cols = arr.shape
        for r in range(rows):
            for c in range(cols):
                ax.text(
                    c,
                    r,
                    f"{arr[r, c]:.2f}",
                    ha="center",
                    va="center",
                    fontsize=ANNOTATION_FONT_SIZE,
                )


def make_scatter(
    ax: Axes,
    x: Sequence[float],
    y: Sequence[float],
    label: str | None = None,
    color: str | None = None,
    size: float = 50.0,
    alpha: float = 0.7,
) -> None:
    """Renders a validated 1D scatter series using the figures4papers palette."""
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if x_arr.ndim != 1 or y_arr.ndim != 1 or len(x_arr) != len(y_arr):
        raise ValueError("make_scatter: x and y must be same-length 1D arrays")
    ax.scatter(
        x_arr,
        y_arr,
        label=label,
        color=color or PALETTE["blue_main"],
        s=size,
        alpha=alpha,
    )


def format_power_of_two_ticks(ax: Axes, values: Iterable[int]) -> None:
    """Applies clean log2 x-axis ticks for power-of-two batch sizes."""
    unique_sorted = sorted({int(v) for v in values if int(v) > 0})
    if not unique_sorted:
        return
    ax.set_xscale("log", base=2)
    ax.set_xticks(unique_sorted)
    ax.set_xticklabels([str(v) for v in unique_sorted])
