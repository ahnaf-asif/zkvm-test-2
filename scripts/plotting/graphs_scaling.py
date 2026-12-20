"""Graphs 3 & 4: Off-chain prover latency shard steps and range bit-width sensitivity.

Implements Section 6.2 of `documentation/context.pdf`:
- Graph 3: Off-Chain Prover Latency (T_core) & Shard Step-Functions vs. Batch Size n.
- Graph 4: Range Bit-Width Sensitivity (b in {1, 8, 16, 32, 64, 96, 120}).
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .constants import (
    ANNOTATION_FONT_SIZE,
    BIT_WIDTH_SERIES,
    COMPACT_AXES_LINEWIDTH,
    COMPACT_FONT_SIZE,
    DASHED_LINE_WIDTH,
    DEFAULT_BATCH_WORKLOAD,
    DEFAULT_COLORS,
    DEFAULT_RANGE_BATCH_N,
    DEFAULT_W2_BIT_WIDTH,
    DUAL_PANEL_FIGSIZE,
    GRAPH_FILENAMES,
    GRID_ALPHA,
    PALETTE,
    SINGLE_PANEL_FIGSIZE,
    VM_COLORS,
    VM_DISPLAY_NAMES,
    VM_MARKERS,
)
from .data_loader import (
    aggregate_mean_std,
    filter_core_prove_rows,
    filter_ok_rows,
    ordered_present_vms,
)
from .style import (
    FigureStyle,
    apply_publication_style,
    create_subplots,
    finalize_figure,
    format_power_of_two_ticks,
    make_trend,
)

CYCLES_KILO_DIVISOR: float = 1_000.0
LINEAR_REF_START_BIT_WIDTH: int = 8
SHARD_STEP_MARKER_SIZE: float = 11.0


def _vm_style(vm: str, idx: int) -> tuple[str, str, str]:
    color = VM_COLORS.get(vm, DEFAULT_COLORS[idx % len(DEFAULT_COLORS)])
    marker = VM_MARKERS.get(vm, "o")
    label = VM_DISPLAY_NAMES.get(vm, vm.upper())
    return color, marker, label


def plot_graph_3_prover_latency(
    offchain_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
    workload: str = DEFAULT_BATCH_WORKLOAD,
) -> list[Path]:
    """Graph 3: Off-Chain Core Prover Latency T_core & Shard Step-Functions vs. n."""
    apply_publication_style(
        FigureStyle(font_size=COMPACT_FONT_SIZE, axes_linewidth=COMPACT_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 1, figsize=SINGLE_PANEL_FIGSIZE)
    ax = axes[0]

    core_ok = filter_core_prove_rows(filter_ok_rows(offchain_df))
    target_workload = workload.strip().upper()
    subset = core_ok[core_ok["workload"] == target_workload].copy()
    if target_workload == "W2":
        default_width = subset[subset["param_value"] == DEFAULT_W2_BIT_WIDTH]
        if not default_width.empty:
            subset = default_width.copy()
    if subset.empty:
        subset = core_ok.copy()
    if subset.empty:
        raise ValueError("Graph 3 requires at least one CoreProve OK row with prove_ms > 0")

    agg = aggregate_mean_std(subset, group_cols=("vm", "batch_n"), value_col="prove_s")
    shard_agg = (
        subset.groupby(["vm", "batch_n"])["shards"].max().reset_index()
    )
    merged = agg.merge(shard_agg, on=["vm", "batch_n"], how="left")

    all_batches: list[int] = []
    for idx, vm in enumerate(ordered_present_vms(merged)):
        sub = merged[merged["vm"] == vm].sort_values("batch_n")
        if sub.empty:
            continue
        color, marker, label = _vm_style(vm, idx)
        xs = sub["batch_n"].to_numpy(dtype=float)
        ys = sub["mean"].to_numpy(dtype=float)
        stds = sub["std"].to_numpy(dtype=float)
        shards = sub["shards"].to_numpy(dtype=float)
        all_batches.extend(int(v) for v in xs)

        make_trend(
            ax=ax,
            x=xs,
            y_series=[ys],
            labels=[label],
            colors=[color],
            y_stds=[stds],
            markers=[marker],
            show_shadow=True,
        )

        # Highlight shard-boundary transitions where N_shards increments
        for pos in range(1, len(shards)):
            if shards[pos] > shards[pos - 1]:
                ax.scatter(
                    [xs[pos]],
                    [ys[pos]],
                    s=SHARD_STEP_MARKER_SIZE**2,
                    facecolors="none",
                    edgecolors=color,
                    linewidths=2.0,
                    zorder=5,
                )
                ax.annotate(
                    f"{int(shards[pos])}s",
                    xy=(xs[pos], ys[pos]),
                    xytext=(4.0, 6.0),
                    textcoords="offset points",
                    fontsize=ANNOTATION_FONT_SIZE - 2,
                    color=color,
                )

    format_power_of_two_ticks(ax, all_batches)
    ax.set_xlabel("Batch Size ($n$)")
    ax.set_ylabel("Core Proving Latency $T_{\\mathrm{core}}$ (seconds)")
    ax.set_title(
        f"Off-Chain Prover Latency & Shard Step-Functions ({workload}, Apple M1)"
    )
    ax.grid(axis="y", alpha=GRID_ALPHA)
    ax.legend(loc="upper left")

    return finalize_figure(fig, out_dir / GRAPH_FILENAMES[3], formats=formats)


def plot_graph_4_bit_width_sensitivity(
    offchain_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
    batch_n: int = DEFAULT_RANGE_BATCH_N,
) -> list[Path]:
    """Graph 4: Range Bit-Width Sensitivity (Cycles & Prover Time vs. b)."""
    apply_publication_style(
        FigureStyle(font_size=COMPACT_FONT_SIZE, axes_linewidth=COMPACT_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 2, figsize=DUAL_PANEL_FIGSIZE)
    ax_cycles, ax_time = axes[0], axes[1]

    ok = filter_ok_rows(offchain_df)
    range_rows = ok[
        (ok["batch_n"] == batch_n)
        & (
            ((ok["workload"] == "W1") & (ok["param_value"] == 1))
            | ((ok["workload"] == "W2") & (ok["param_value"].isin(BIT_WIDTH_SERIES)))
        )
    ].copy()
    if range_rows.empty:
        range_rows = ok[ok["workload"].isin(["W1", "W2"])].copy()
    if range_rows.empty:
        raise ValueError("Graph 4 requires W1/W2 rows across range bit-widths")

    cyc_agg = aggregate_mean_std(
        range_rows, group_cols=("vm", "param_value"), value_col="cycles_user"
    )
    core_range_rows = filter_core_prove_rows(range_rows)
    time_agg = aggregate_mean_std(
        core_range_rows, group_cols=("vm", "param_value"), value_col="prove_s"
    )

    present_bits = sorted({int(v) for v in cyc_agg["param_value"].dropna().unique()})
    first_vm_anchor: float | None = None

    for idx, vm in enumerate(ordered_present_vms(cyc_agg)):
        color, marker, label = _vm_style(vm, idx)

        c_sub = cyc_agg[cyc_agg["vm"] == vm].sort_values("param_value")
        if not c_sub.empty:
            xs = c_sub["param_value"].to_numpy(dtype=float)
            ys_k = c_sub["mean"].to_numpy(dtype=float) / CYCLES_KILO_DIVISOR
            if first_vm_anchor is None:
                anchor_row = c_sub[c_sub["param_value"] == LINEAR_REF_START_BIT_WIDTH]
                if not anchor_row.empty:
                    first_vm_anchor = float(anchor_row["mean"].iloc[0]) / CYCLES_KILO_DIVISOR
            make_trend(
                ax=ax_cycles,
                x=xs,
                y_series=[ys_k],
                labels=[label],
                colors=[color],
                markers=[marker],
                show_shadow=False,
            )

        t_sub = time_agg[time_agg["vm"] == vm].sort_values("param_value")
        if not t_sub.empty:
            xs_t = t_sub["param_value"].to_numpy(dtype=float)
            ys_t = t_sub["mean"].to_numpy(dtype=float)
            stds_t = t_sub["std"].to_numpy(dtype=float)
            make_trend(
                ax=ax_time,
                x=xs_t,
                y_series=[ys_t],
                labels=[label],
                colors=[color],
                y_stds=[stds_t],
                markers=[marker],
                show_shadow=True,
            )

    # Overlay theoretical Theta(b) bit-decomposition reference slope anchored at b=8
    if first_vm_anchor is not None and len(present_bits) >= 2:
        ref_x = np.asarray(
            [b for b in present_bits if b >= LINEAR_REF_START_BIT_WIDTH], dtype=float
        )
        if len(ref_x) >= 2:
            ref_y = first_vm_anchor * (ref_x / float(LINEAR_REF_START_BIT_WIDTH))
            ax_cycles.plot(
                ref_x,
                ref_y,
                linestyle=":",
                linewidth=DASHED_LINE_WIDTH,
                color=PALETTE["neutral_dark"],
                label="$\\Theta(b)$ Bit-Decomp. Ref.",
            )

    for axis in (ax_cycles, ax_time):
        axis.set_xticks(present_bits)
        axis.set_xticklabels([str(b) for b in present_bits])
        axis.set_xlabel("Range Bit-Width ($b$)")
        axis.grid(axis="y", alpha=GRID_ALPHA)

    ax_cycles.set_ylabel("Guest Cycles $C_{\\mathrm{user}}$ ($\\times 10^3$)")
    ax_cycles.set_title(f"Cycle Sensitivity vs. Bit-Width ($n={batch_n}$)")
    ax_cycles.legend(loc="upper left")

    ax_time.set_ylabel("Core Proving Latency $T_{\\mathrm{core}}$ (seconds)")
    ax_time.set_title(f"Proving Time vs. Bit-Width ($n={batch_n}$)")
    ax_time.legend(loc="upper left")

    return finalize_figure(fig, out_dir / GRAPH_FILENAMES[4], formats=formats)
