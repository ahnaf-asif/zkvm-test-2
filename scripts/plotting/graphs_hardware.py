"""Graphs 5 & 6: M1 8 GB RAM ceiling (OOM) and Precompile vs. BigInt grouped bars.

Implements Section 6.2 of `documentation/context.pdf`:
- Graph 5: Hardware Memory Ceiling on Consumer Silicon (Peak RAM M_peak vs. 8 GB M1 limit).
- Graph 6: Precompile Acceleration (W4) vs. Non-Native BigInt Penalty (W5).
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from .constants import (
    ANNOTATION_FONT_SIZE,
    BAR_AXES_LINEWIDTH,
    BAR_PANEL_FONT_SIZE,
    BIGINT_LIMB_BITS,
    BITS_PER_U32_LIMB,
    COMPACT_AXES_LINEWIDTH,
    COMPACT_FONT_SIZE,
    DASHED_LINE_WIDTH,
    DEFAULT_BATCH_WORKLOAD,
    DEFAULT_COLORS,
    DEFAULT_W2_BIT_WIDTH,
    GRAPH_FILENAMES,
    GRID_ALPHA,
    HASH_ALG_ALL,
    M1_RAM_CEILING_GB,
    OOM_MARKER_SIZE,
    PALETTE,
    SINGLE_PANEL_FIGSIZE,
    VM_COLORS,
    VM_DISPLAY_NAMES,
    VM_HATCHES,
    VM_MARKERS,
    WIDE_BAR_FIGSIZE,
)
from .data_loader import (
    aggregate_mean_std,
    filter_core_prove_rows,
    filter_ok_rows,
    filter_oom_rows,
    ordered_present_vms,
)
from .style import (
    FigureStyle,
    apply_publication_style,
    create_subplots,
    finalize_figure,
    format_power_of_two_ticks,
    make_grouped_bar,
    make_trend,
)

RAM_Y_AXIS_HEADROOM_GB: float = 1.2
BAR_TOP_HEADROOM_FACTOR: float = 1.15
SHARED_LEGEND_TOP_RECT: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 0.91)
SHARED_LEGEND_ANCHOR_XY: tuple[float, float] = (0.5, 0.99)


def _vm_visuals(vm: str, idx: int) -> tuple[str, str, str, str]:
    color = VM_COLORS.get(vm, DEFAULT_COLORS[idx % len(DEFAULT_COLORS)])
    marker = VM_MARKERS.get(vm, "o")
    hatch = VM_HATCHES.get(vm, "")
    label = VM_DISPLAY_NAMES.get(vm, vm.upper())
    return color, marker, hatch, label


def plot_graph_5_ram_ceiling(
    offchain_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
    workload: str = DEFAULT_BATCH_WORKLOAD,
) -> list[Path]:
    """Graph 5: Peak Physical RAM (M_peak in GB) vs. Batch Size n against 8 GB M1 limit."""
    apply_publication_style(
        FigureStyle(font_size=COMPACT_FONT_SIZE, axes_linewidth=COMPACT_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 1, figsize=SINGLE_PANEL_FIGSIZE)
    ax = axes[0]

    target_workload = workload.strip().upper()
    scoped = offchain_df[offchain_df["workload"] == target_workload].copy()
    if target_workload == "W2":
        default_width = scoped[scoped["param_value"] == DEFAULT_W2_BIT_WIDTH]
        if not default_width.empty:
            scoped = default_width.copy()
    if scoped.empty:
        scoped = offchain_df.copy()

    ok_rows = filter_ok_rows(scoped)
    core_ok = filter_core_prove_rows(ok_rows)
    if not core_ok.empty:
        ok_rows = core_ok
    ok_rows = ok_rows[ok_rows["peak_rss_gb"] > 0.0]
    oom_rows = filter_oom_rows(scoped)

    if ok_rows.empty and oom_rows.empty:
        raise ValueError("Graph 5 requires rows with peak_rss_mb > 0 or OOM status")

    agg = aggregate_mean_std(
        ok_rows, group_cols=("vm", "batch_n"), value_col="peak_rss_gb"
    )

    all_batches: list[int] = []
    oom_legend_added = False

    for idx, vm in enumerate(ordered_present_vms(scoped)):
        color, marker, _, label = _vm_visuals(vm, idx)
        sub = agg[agg["vm"] == vm].sort_values("batch_n")
        if not sub.empty:
            xs = sub["batch_n"].to_numpy(dtype=float)
            ys = sub["mean"].to_numpy(dtype=float)
            stds = sub["std"].to_numpy(dtype=float)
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

        vm_oom = oom_rows[oom_rows["vm"] == vm].sort_values("batch_n")
        if not vm_oom.empty:
            first_oom_n = float(vm_oom["batch_n"].iloc[0])
            all_batches.append(int(first_oom_n))
            ax.scatter(
                [first_oom_n],
                [M1_RAM_CEILING_GB],
                marker="X",
                s=OOM_MARKER_SIZE,
                color=color,
                edgecolors="#1A1A1A",
                linewidths=1.2,
                zorder=6,
                label="OOM Ceiling Hit" if not oom_legend_added else None,
            )
            oom_legend_added = True
            ax.annotate(
                f"{label} OOM",
                xy=(first_oom_n, M1_RAM_CEILING_GB),
                xytext=(0.0, 9.0),
                textcoords="offset points",
                ha="center",
                fontsize=ANNOTATION_FONT_SIZE - 1,
                color=color,
            )

    ax.axhline(
        M1_RAM_CEILING_GB,
        color=PALETTE["red_strong"],
        linestyle="--",
        linewidth=DASHED_LINE_WIDTH,
        label=f"Apple M1 RAM Ceiling ({M1_RAM_CEILING_GB:.0f} GB)",
    )

    format_power_of_two_ticks(ax, all_batches)
    ax.set_ylim(0.0, M1_RAM_CEILING_GB + RAM_Y_AXIS_HEADROOM_GB)
    ax.set_xlabel("Batch Size ($n$)")
    ax.set_ylabel("Peak Physical RAM $M_{\\mathrm{peak}}$ (GB)")
    ax.set_title(f"Hardware Memory Ceiling on Consumer Silicon ({workload})")
    ax.grid(axis="y", alpha=GRID_ALPHA)
    ax.legend(loc="upper left")

    return finalize_figure(fig, out_dir / GRAPH_FILENAMES[5], formats=formats)


def plot_graph_6_precompile_vs_bigint(
    offchain_df: pd.DataFrame,
    out_dir: Path,
    formats: Sequence[str],
    w4_hash_alg: str = HASH_ALG_ALL,
) -> list[Path]:
    """Graph 6: Grouped comparison of W4 Precompile Acceleration vs. W5 BigInt Wall."""
    apply_publication_style(
        FigureStyle(font_size=BAR_PANEL_FONT_SIZE, axes_linewidth=BAR_AXES_LINEWIDTH)
    )
    fig, axes = create_subplots(1, 2, figsize=WIDE_BAR_FIGSIZE)
    ax_w4, ax_w5 = axes[0], axes[1]

    core_ok = filter_core_prove_rows(filter_ok_rows(offchain_df))
    w4 = core_ok[core_ok["workload"] == "W4"].copy()
    normalized_alg = w4_hash_alg.strip().lower()
    if normalized_alg != HASH_ALG_ALL:
        w4 = w4[w4["hash_alg"].astype(str).str.strip().str.lower() == normalized_alg]
    w5 = core_ok[core_ok["workload"] == "W5"].copy()
    if w4.empty and w5.empty:
        raise ValueError("Graph 6 requires CoreProve OK rows for W4 and/or W5")

    vms = ordered_present_vms(pd.concat([w4, w5], ignore_index=True))
    colors = [_vm_visuals(vm, i)[0] for i, vm in enumerate(vms)]
    hatches = [_vm_visuals(vm, i)[2] for i, vm in enumerate(vms)]
    labels = [_vm_visuals(vm, i)[3] for i, vm in enumerate(vms)]

    # Left panel: W4 Unpatched vs Precompile-Accelerated
    w4_categories = ("W4 Unpatched\n(Pure RISC-V ALU)", "W4 Precompiled\n(Syscall Accel.)")
    w4_series: list[list[float]] = []
    for vm in vms:
        unpatched_vals = w4[(w4["vm"] == vm) & (~w4["precompiles"])]["prove_s"]
        precomp_vals = w4[(w4["vm"] == vm) & (w4["precompiles"])]["prove_s"]
        w4_series.append(
            [
                float(unpatched_vals.mean()) if not unpatched_vals.empty else 0.0,
                float(precomp_vals.mean()) if not precomp_vals.empty else 0.0,
            ]
        )

    make_grouped_bar(
        ax=ax_w4,
        categories=w4_categories,
        series=w4_series,
        labels=labels,
        ylabel="Core Proving Latency $T_{\\mathrm{core}}$ (seconds)",
        colors=colors,
        hatches=hatches,
        annotate=True,
        annotate_fmt="{:.2f}",
    )
    ax_w4.set_title("W4 Hashing: Unpatched vs. Precompile Acceleration")
    max_w4 = float(np.max(w4_series)) if w4_series else 0.0
    if max_w4 > 0.0:
        ax_w4.set_ylim(0.0, max_w4 * BAR_TOP_HEADROOM_FACTOR)
    ax_w4.grid(axis="y", alpha=GRID_ALPHA)

    # Right panel: W5 Multi-Limb BigInt Scaling (256..2048-bit, log scale)
    present_limbs = [
        bits
        for bits in BIGINT_LIMB_BITS
        if not w5[w5["param_value"] == bits].empty
    ]
    if not present_limbs:
        present_limbs = list(BIGINT_LIMB_BITS)

    w5_categories = [
        f"{bits}-bit\n({bits // BITS_PER_U32_LIMB} limbs)" for bits in present_limbs
    ]
    w5_series: list[list[float]] = []
    for vm in vms:
        vm_vals: list[float] = []
        for bits in present_limbs:
            sub = w5[(w5["vm"] == vm) & (w5["param_value"] == bits)]["prove_s"]
            vm_vals.append(float(sub.mean()) if not sub.empty else 0.0)
        w5_series.append(vm_vals)

    make_grouped_bar(
        ax=ax_w5,
        categories=w5_categories,
        series=w5_series,
        labels=labels,
        ylabel="Core Proving Latency $T_{\\mathrm{core}}$ (seconds, log scale)",
        colors=colors,
        hatches=hatches,
        annotate=False,
    )
    if np.any(np.asarray(w5_series, dtype=float) > 0.0):
        ax_w5.set_yscale("log")
    ax_w5.set_title("W5 Non-Native Fixed-Limb BigInt Wall ($\\mathcal{O}(k^2)$)")
    ax_w5.grid(axis="y", which="both", alpha=GRID_ALPHA)

    handles, legend_labels = ax_w4.get_legend_handles_labels()
    fig.legend(
        handles,
        legend_labels,
        loc="upper center",
        ncol=len(vms),
        frameon=False,
        bbox_to_anchor=SHARED_LEGEND_ANCHOR_XY,
    )

    return finalize_figure(
        fig,
        out_dir / GRAPH_FILENAMES[6],
        formats=formats,
        tight_rect=SHARED_LEGEND_TOP_RECT,
    )
