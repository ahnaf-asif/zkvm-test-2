#!/usr/bin/env python3
"""Step 7 (Section 6.2 of documentation/context.pdf):
Generate publication-ready figures (Graphs 1-6) styled after ChenLiu-1996/figures4papers.

Examples:
    # Preview all 6 figures using analytical synthetic data (Equations 5-7)
    .venv/bin/python scripts/05_plot_figures.py --demo

    # Render from real benchmark CSV outputs
    .venv/bin/python scripts/05_plot_figures.py \\
        --offchain-csv results/offchain_metrics_m1_tr2.csv \\
        --evm-csv results/evm_gas_metrics_tr2.csv \\
        --out-dir results/figures --formats pdf png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

# Ensure `scripts/` is on sys.path regardless of caller working directory.
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from plotting.constants import (  # noqa: E402
    ALL_GRAPH_IDS,
    DEFAULT_BATCH_WORKLOAD,
    DEFAULT_EXPORT_FORMATS,
    DEFAULT_OUT_DIR,
    DEFAULT_RANGE_BATCH_N,
    HASH_ALG_ALL,
    SUPPORTED_W4_HASH_ALGS,
)
from plotting.data_loader import load_evm_csv, load_offchain_csv  # noqa: E402
from plotting.demo_data import (  # noqa: E402
    generate_demo_evm_df,
    generate_demo_offchain_df,
)
from plotting.graphs_evm import (  # noqa: E402
    plot_graph_1_evm_gas,
    plot_graph_2_amortized_gas,
)
from plotting.graphs_hardware import (  # noqa: E402
    plot_graph_5_ram_ceiling,
    plot_graph_6_precompile_vs_bigint,
)
from plotting.graphs_scaling import (  # noqa: E402
    plot_graph_3_prover_latency,
    plot_graph_4_bit_width_sensitivity,
)

EVM_GRAPH_IDS: frozenset[int] = frozenset({1, 2})
OFFCHAIN_GRAPH_IDS: frozenset[int] = frozenset({3, 4, 5, 6})


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parses CLI flags for Test Run #2 figure generation."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate Test Run #2 publication figures (Graphs 1-6) "
            "using the figures4papers house style."
        )
    )
    parser.add_argument(
        "--offchain-csv",
        nargs="+",
        type=Path,
        default=None,
        help="One or more off-chain RunMetrics CSV paths (for Graphs 3-6).",
    )
    parser.add_argument(
        "--evm-csv",
        nargs="+",
        type=Path,
        default=None,
        help="One or more on-chain EVM gas CSV paths (for Graphs 1-2).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(DEFAULT_OUT_DIR),
        help=f"Output directory for rendered figures (default: {DEFAULT_OUT_DIR}).",
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        default=list(DEFAULT_EXPORT_FORMATS),
        help="Export formats (default: pdf png).",
    )
    parser.add_argument(
        "--graphs",
        nargs="+",
        default=["all"],
        help="Graph IDs to render: 'all' or subset of 1 2 3 4 5 6.",
    )
    parser.add_argument(
        "--workload",
        default=DEFAULT_BATCH_WORKLOAD,
        help=f"Target workload for Graphs 3 & 5 batch sweeps (default: {DEFAULT_BATCH_WORKLOAD}).",
    )
    parser.add_argument(
        "--range-batch-n",
        type=int,
        default=DEFAULT_RANGE_BATCH_N,
        help=f"Batch size n for Graph 4 bit-width sweep (default: {DEFAULT_RANGE_BATCH_N}).",
    )
    parser.add_argument(
        "--w4-hash-alg",
        choices=list(SUPPORTED_W4_HASH_ALGS),
        default=HASH_ALG_ALL,
        help="Filter Graph 6 W4 bars by hash algorithm: all, sha256, or keccak256 (default: all).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Generate synthetic preview datasets following context.pdf Equations 5-7.",
    )
    return parser.parse_args(argv)


def resolve_graph_ids(raw_graphs: Sequence[str]) -> list[int]:
    """Resolves CLI `--graphs` tokens into a sorted, validated list of graph IDs."""
    lowered = [token.strip().lower() for token in raw_graphs]
    if "all" in lowered:
        return list(ALL_GRAPH_IDS)

    selected: list[int] = []
    for token in lowered:
        try:
            graph_id = int(token)
        except ValueError as err:
            raise ValueError(
                f"Invalid graph ID '{token}': expected 'all' or integers in {ALL_GRAPH_IDS}"
            ) from err
        if graph_id not in ALL_GRAPH_IDS:
            raise ValueError(
                f"Unsupported graph ID {graph_id}: expected subset of {ALL_GRAPH_IDS}"
            )
        if graph_id not in selected:
            selected.append(graph_id)
    return sorted(selected)


def render_requested_graphs(args: argparse.Namespace) -> list[Path]:
    """Loads datasets (or synthetic demo data) and renders all requested figures."""
    graph_ids = resolve_graph_ids(args.graphs)
    needs_evm = any(gid in EVM_GRAPH_IDS for gid in graph_ids)
    needs_offchain = any(gid in OFFCHAIN_GRAPH_IDS for gid in graph_ids)

    evm_df = None
    offchain_df = None

    if args.demo:
        if needs_evm:
            evm_df = generate_demo_evm_df()
        if needs_offchain:
            offchain_df = generate_demo_offchain_df()
    else:
        if needs_evm:
            if not args.evm_csv:
                raise ValueError(
                    "Graphs 1-2 require `--evm-csv <path>` (or pass `--demo` for preview)."
                )
            evm_df = load_evm_csv(args.evm_csv)
        if needs_offchain:
            if not args.offchain_csv:
                raise ValueError(
                    "Graphs 3-6 require `--offchain-csv <path>` (or pass `--demo` for preview)."
                )
            offchain_df = load_offchain_csv(args.offchain_csv)

    saved: list[Path] = []
    for gid in graph_ids:
        if gid == 1 and evm_df is not None:
            saved.extend(plot_graph_1_evm_gas(evm_df, args.out_dir, args.formats))
        elif gid == 2 and evm_df is not None:
            saved.extend(plot_graph_2_amortized_gas(evm_df, args.out_dir, args.formats))
        elif gid == 3 and offchain_df is not None:
            saved.extend(
                plot_graph_3_prover_latency(
                    offchain_df, args.out_dir, args.formats, workload=args.workload
                )
            )
        elif gid == 4 and offchain_df is not None:
            saved.extend(
                plot_graph_4_bit_width_sensitivity(
                    offchain_df, args.out_dir, args.formats, batch_n=args.range_batch_n
                )
            )
        elif gid == 5 and offchain_df is not None:
            saved.extend(
                plot_graph_5_ram_ceiling(
                    offchain_df, args.out_dir, args.formats, workload=args.workload
                )
            )
        elif gid == 6 and offchain_df is not None:
            saved.extend(
                plot_graph_6_precompile_vs_bigint(
                    offchain_df,
                    args.out_dir,
                    args.formats,
                    w4_hash_alg=args.w4_hash_alg,
                )
            )
    return saved


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning POSIX exit code."""
    try:
        args = parse_args(argv)
        saved_paths = render_requested_graphs(args)
    except (ValueError, FileNotFoundError) as err:
        print(f"05_plot_figures error: {err}", file=sys.stderr)
        return 1

    for path in saved_paths:
        print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
