"""Graphs 1 & 2: On-chain EVM verification gas and amortized per-input gas.

Implements Section 6.2 of `documentation/context.pdf`:
- Graph 1: EVM Verification Gas (G_total) vs. Batch Size n (P1 vs. P2 crossover).
- Graph 2: Amortized Gas per Input (G_total / n, log-scale) vs. Batch Size n.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .constants import (
    ANNOTATION_FONT_SIZE,
    COMPACT_AXES_LINEWIDTH,
    COMPACT_FONT_SIZE,
    DEFAULT_COLORS,
    EVM_SERIES_COLORS,
    EVM_SERIES_MARKERS,
    GRAPH_FILENAMES,
    GRID_ALPHA,
    PALETTE,
    POLICY_LABELS,
    POLICY_LINESTYLES,
    SINGLE_PANEL_FIGSIZE,
    VM_DISPLAY_NAMES,
)
from .data_loader import aggregate_mean_std
from .style import (
    FigureStyle,
    apply_publication_style,
    create_subplots,
    finalize_figure,
    format_power_of_two_ticks,
    make_trend,
)

GAS_KILO_DIVISOR: float = 1_000.0
CROSSOVER_TEXT_OFFSET_XY: tuple[float, float] = (-165.0, 26.0)
TARGET_POLICIES: tuple[str, ...] = ("RawCommitArray", "HashCommit")


def _series_color_and_marker(
    vm: str,
    proving_system: str,
    fallback_idx: int,
) -> tuple[str, str]:
    key = (vm, proving_system)
    color = EVM_SERIES_COLORS.get(
        key, DEFAULT_COLORS[fallback_idx % len(DEFAULT_COLORS)]
    )
    marker = EVM_SERIES_MARKERS.get(key, "o")
    return color, marker


def _series_label(vm: str, proving_system: str, policy: str) -> str:
    vm_name = VM_DISPLAY_NAMES.get(vm, vm.upper())
    sys_name = proving_system.upper() if proving_system == "plonk" else proving_system.capitalize()
    pol_short = "P1" if policy == "RawCommitArray" else "P2"
    return f"{vm_name} ({sys_name}) — {pol_short}"


def plot_graph_1_evm_gas(
    evm_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
) -> list[Path]:
    """Graph 1: On-Chain EVM Verification Gas G_total vs. Batch Size n (P1 vs. P2)."""
    apply_publication_style(
        FigureStyle(font_size=COMPACT_FONT_SIZE, axes_linewidth=COMPACT_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 1, figsize=SINGLE_PANEL_FIGSIZE)
    ax = axes[0]

    agg = aggregate_mean_std(
        evm_df,
        group_cols=("vm", "proving_system", "policy", "batch_n"),
        value_col="gas_total",
    )

    pairs = sorted(
        {(str(r.vm), str(r.proving_system)) for r in agg.itertuples(index=False)}
    )
    all_batches: list[int] = []
    annotation_anchor: tuple[float, float, float] | None = None

    for pair_idx, (vm, system) in enumerate(pairs):
        color, marker = _series_color_and_marker(vm, system, pair_idx)
        for policy in TARGET_POLICIES:
            sub = agg[
                (agg["vm"] == vm)
                & (agg["proving_system"] == system)
                & (agg["policy"] == policy)
            ].sort_values("batch_n")
            if sub.empty:
                continue

            xs = sub["batch_n"].to_numpy(dtype=float)
            ys_k = sub["mean"].to_numpy(dtype=float) / GAS_KILO_DIVISOR
            stds_k = sub["std"].to_numpy(dtype=float) / GAS_KILO_DIVISOR
            all_batches.extend(int(v) for v in xs)

            make_trend(
                ax=ax,
                x=xs,
                y_series=[ys_k],
                labels=[_series_label(vm, system, policy)],
                colors=[color],
                y_stds=[stds_k],
                linestyles=[POLICY_LINESTYLES.get(policy, "-")],
                markers=[marker],
                show_shadow=True,
            )

        # Capture P1 vs P2 divergence at largest batch for SP1 Groth16 (or first pair)
        if annotation_anchor is None or (vm == "sp1" and system == "groth16"):
            p1_sub = agg[
                (agg["vm"] == vm)
                & (agg["proving_system"] == system)
                & (agg["policy"] == "RawCommitArray")
            ].sort_values("batch_n")
            p2_sub = agg[
                (agg["vm"] == vm)
                & (agg["proving_system"] == system)
                & (agg["policy"] == "HashCommit")
            ].sort_values("batch_n")
            if not p1_sub.empty and not p2_sub.empty:
                max_n = float(p1_sub["batch_n"].iloc[-1])
                p1_max_k = float(p1_sub["mean"].iloc[-1]) / GAS_KILO_DIVISOR
                p2_match = p2_sub[p2_sub["batch_n"] == p1_sub["batch_n"].iloc[-1]]
                if not p2_match.empty:
                    p2_max_k = float(p2_match["mean"].iloc[-1]) / GAS_KILO_DIVISOR
                    annotation_anchor = (max_n, p1_max_k, p1_max_k - p2_max_k)

    if annotation_anchor is not None:
        max_n, p1_y, delta_k = annotation_anchor
        ax.annotate(
            f"P1 overhead @ n={int(max_n)}: +{delta_k:.1f}k gas",
            xy=(max_n, p1_y),
            xytext=CROSSOVER_TEXT_OFFSET_XY,
            textcoords="offset points",
            fontsize=ANNOTATION_FONT_SIZE,
            color=PALETTE["red_strong"],
            arrowprops={"arrowstyle": "->", "color": PALETTE["red_strong"], "lw": 1.6},
        )

    format_power_of_two_ticks(ax, all_batches)
    ax.set_xlabel("Batch Size ($n$)")
    ax.set_ylabel("Total On-Chain Verification Gas ($\\times 10^3$ Gas)")
    ax.set_title("On-Chain EVM Settlement Gas: Policy P1 vs. Policy P2")
    ax.grid(axis="y", alpha=GRID_ALPHA)
    ax.legend(ncol=2, loc="upper left")

    return finalize_figure(fig, out_dir / GRAPH_FILENAMES[1], formats=formats)


def plot_graph_2_amortized_gas(
    evm_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
) -> list[Path]:
    """Graph 2: Amortized Gas per Validated Input (G_total / n) on Log-Scale."""
    apply_publication_style(
        FigureStyle(font_size=COMPACT_FONT_SIZE, axes_linewidth=COMPACT_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 1, figsize=SINGLE_PANEL_FIGSIZE)
    ax = axes[0]

    working = evm_df.copy()
    if working["gas_amort"].isna().any():
        working["gas_amort"] = working["gas_total"] / working["batch_n"]

    agg = aggregate_mean_std(
        working,
        group_cols=("vm", "proving_system", "policy", "batch_n"),
        value_col="gas_amort",
    )

    pairs = sorted(
        {(str(r.vm), str(r.proving_system)) for r in agg.itertuples(index=False)}
    )
    all_batches: list[int] = []

    for pair_idx, (vm, system) in enumerate(pairs):
        color, marker = _series_color_and_marker(vm, system, pair_idx)
        for policy in TARGET_POLICIES:
            sub = agg[
                (agg["vm"] == vm)
                & (agg["proving_system"] == system)
                & (agg["policy"] == policy)
            ].sort_values("batch_n")
            if sub.empty:
                continue

            xs = sub["batch_n"].to_numpy(dtype=float)
            ys = sub["mean"].to_numpy(dtype=float)
            all_batches.extend(int(v) for v in xs)

            make_trend(
                ax=ax,
                x=xs,
                y_series=[ys],
                labels=[_series_label(vm, system, policy)],
                colors=[color],
                linestyles=[POLICY_LINESTYLES.get(policy, "-")],
                markers=[marker],
                show_shadow=False,
            )

    format_power_of_two_ticks(ax, all_batches)
    ax.set_yscale("log")
    ax.set_xlabel("Batch Size ($n$)")
    ax.set_ylabel("Amortized Gas per Input ($G_{\\mathrm{total}} / n$, log scale)")
    ax.set_title("Amortized L1 Settlement Cost per Validated Input")
    ax.grid(axis="y", which="both", alpha=GRID_ALPHA)
    ax.legend(ncol=2, loc="upper right")

    return finalize_figure(fig, out_dir / GRAPH_FILENAMES[2], formats=formats)
