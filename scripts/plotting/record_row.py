#!/usr/bin/env python3
"""Appends a measured RunMetrics JSON + OS Peak RSS log to a canonical CSV file.

Supports both macOS BSD `/usr/bin/time -l` (bytes) and GNU `/usr/bin/time -v`
(kibibytes). If the prover was killed by OOM before emitting JSON, synthesizes
a schema-valid OOM row so Graph 5 records the exact hardware memory ceiling.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from plotting.constants import (  # noqa: E402
    M1_RAM_CEILING_GB,
    MIB_PER_GIB,
    OFFCHAIN_REQUIRED_COLUMNS,
    STATUS_OK,
    STATUS_OOM,
)

BYTES_PER_MIB: float = 1024.0 * 1024.0
KIB_PER_MIB: float = 1024.0
OOM_FALLBACK_MB: float = M1_RAM_CEILING_GB * MIB_PER_GIB
MACOS_RSS_PATTERN = re.compile(r"(\d+)\s+maximum resident set size", re.IGNORECASE)
LINUX_RSS_PATTERN = re.compile(
    r"maximum resident set size \(kbytes\):\s*(\d+)", re.IGNORECASE
)


def parse_peak_rss_mb(time_log_text: str) -> float:
    """Extracts peak physical RAM in MiB from BSD or GNU `/usr/bin/time` output."""
    linux_match = LINUX_RSS_PATTERN.search(time_log_text)
    if linux_match:
        return round(int(linux_match.group(1)) / KIB_PER_MIB, 2)

    macos_match = MACOS_RSS_PATTERN.search(time_log_text)
    if macos_match:
        return round(int(macos_match.group(1)) / BYTES_PER_MIB, 2)

    return 0.0


WORKLOAD_NORMALIZATION: dict[str, str] = {
    "w1": "W1",
    "w2": "W2",
    "w3": "W3",
    "w4": "W4",
    "w4a": "W4",
    "w4b": "W4",
    "w5": "W5",
}


def normalize_workload_code(raw: str) -> str:
    """Maps CLI aliases like `w4a`/`w4b` to canonical RunMetrics codes (`W1`-`W5`)."""
    cleaned = raw.strip().lower()
    return WORKLOAD_NORMALIZATION.get(cleaned, raw.strip().upper())


def build_fallback_oom_row(args: argparse.Namespace, peak_mb: float) -> dict[str, object]:
    """Builds a RunMetrics-compatible OOM row when the prover is killed mid-run."""
    return {
        "vm": args.vm,
        "workload": normalize_workload_code(args.workload),
        "batch_n": args.batch_n,
        "param_value": args.param_value,
        "policy": args.policy,
        "hash_alg": args.hash_alg,
        "precompiles": str(args.precompiles).lower(),
        "mode": args.mode,
        "cycles_user": 0,
        "cycles_predicate": 0,
        "cycles_padded": 0,
        "shards": 0,
        "exec_ms": 0.0,
        "prove_ms": 0.0,
        "wrap_ms": 0.0,
        "verify_ms": 0.0,
        "core_proof_bytes": 0,
        "evm_proof_bytes": 0,
        "journal_bytes": 0,
        "peak_rss_mb": max(peak_mb, OOM_FALLBACK_MB),
        "status": STATUS_OOM,
    }


def append_measured_row(args: argparse.Namespace) -> dict[str, object]:
    """Merges JSON metrics + time-log RSS and appends one row to `args.csv`."""
    mem_text = args.mem_log.read_text() if args.mem_log.exists() else ""
    peak_mb = parse_peak_rss_mb(mem_text)

    if args.json_in.exists() and args.json_in.stat().st_size > 0:
        raw = json.loads(args.json_in.read_text())
        row: dict[str, object] = dict(raw)
        row["precompiles"] = str(raw.get("precompiles_enabled", False)).lower()
        row["peak_rss_mb"] = peak_mb if args.exit_code == 0 else max(peak_mb, OOM_FALLBACK_MB)
        if args.exit_code != 0 and row.get("status") == STATUS_OK:
            row["status"] = STATUS_OOM
    else:
        row = build_fallback_oom_row(args, peak_mb)

    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    write_header = not args.csv_out.exists() or args.csv_out.stat().st_size == 0
    with args.csv_out.open("a", newline="") as handle:
        writer = csv.writer(handle)
        if write_header:
            writer.writerow(OFFCHAIN_REQUIRED_COLUMNS)
        writer.writerow([row[col] for col in OFFCHAIN_REQUIRED_COLUMNS])
    return row


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge RunMetrics JSON with peak RSS into CSV.")
    parser.add_argument("--json-in", type=Path, required=True)
    parser.add_argument("--mem-log", type=Path, required=True)
    parser.add_argument("--csv-out", type=Path, required=True)
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--vm", default="sp1")
    parser.add_argument("--workload", default="W2")
    parser.add_argument("--batch-n", type=int, default=1)
    parser.add_argument("--param-value", type=int, default=32)
    parser.add_argument("--policy", default="HashCommit")
    parser.add_argument("--hash-alg", default="Sha256")
    parser.add_argument("--precompiles", default="false")
    parser.add_argument("--mode", default="CoreProve")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    row = append_measured_row(args)
    print(
        f"  -> recorded {row['vm']} {row['workload']} n={row['batch_n']} "
        f"param={row['param_value']} precomp={row['precompiles']} "
        f"prove_ms={float(row['prove_ms']):.1f} peak_rss_mb={row['peak_rss_mb']} "
        f"status={row['status']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
