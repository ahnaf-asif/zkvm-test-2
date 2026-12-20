"""CSV loading, schema validation, and statistical aggregation for Test Run #2."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd

from .constants import (
    EVM_REQUIRED_COLUMNS,
    MIB_PER_GIB,
    MODE_CORE_PROVE,
    MS_PER_SECOND,
    OFFCHAIN_REQUIRED_COLUMNS,
    OOM_STATUS_VALUES,
    STATUS_OK,
    VM_ORDER,
)


def _validate_columns(
    frame: pd.DataFrame,
    required: Sequence[str],
    source_label: str,
) -> None:
    """Raises ValueError if any required schema column is missing."""
    missing = [col for col in required if col not in frame.columns]
    if missing:
        raise ValueError(
            f"{source_label} is missing required column(s): {missing}"
        )


def _normalize_bool_column(series: pd.Series) -> pd.Series:
    """Normalizes string/bool representations (`true`/`false`) to Python bool."""
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin({"true", "1", "yes"})
    )


def load_offchain_csv(paths: Sequence[str | Path]) -> pd.DataFrame:
    """Loads and concatenates one or more RunMetrics off-chain CSV files."""
    if not paths:
        raise ValueError("At least one off-chain CSV path must be provided")

    frames: list[pd.DataFrame] = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"Off-chain CSV not found: {path}")
        df = pd.read_csv(path)
        _validate_columns(df, OFFCHAIN_REQUIRED_COLUMNS, str(path))
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    combined["vm"] = combined["vm"].astype(str).str.strip().str.lower()
    combined["workload"] = combined["workload"].astype(str).str.strip().str.upper()
    combined["precompiles"] = _normalize_bool_column(combined["precompiles"])
    combined["status"] = combined["status"].astype(str).str.strip().str.upper()

    numeric_cols = (
        "batch_n",
        "param_value",
        "cycles_user",
        "cycles_predicate",
        "cycles_padded",
        "shards",
        "exec_ms",
        "prove_ms",
        "wrap_ms",
        "verify_ms",
        "core_proof_bytes",
        "evm_proof_bytes",
        "journal_bytes",
        "peak_rss_mb",
    )
    for col in numeric_cols:
        combined[col] = pd.to_numeric(combined[col], errors="coerce")

    combined["prove_s"] = combined["prove_ms"] / MS_PER_SECOND
    combined["peak_rss_gb"] = combined["peak_rss_mb"] / MIB_PER_GIB
    return combined


def load_evm_csv(paths: Sequence[str | Path]) -> pd.DataFrame:
    """Loads and concatenates one or more on-chain EVM gas CSV files."""
    if not paths:
        raise ValueError("At least one EVM gas CSV path must be provided")

    frames: list[pd.DataFrame] = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"EVM gas CSV not found: {path}")
        df = pd.read_csv(path)
        _validate_columns(df, EVM_REQUIRED_COLUMNS, str(path))
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    combined["vm"] = combined["vm"].astype(str).str.strip().str.lower()
    combined["proving_system"] = (
        combined["proving_system"].astype(str).str.strip().str.lower()
    )
    combined["workload"] = combined["workload"].astype(str).str.strip().str.upper()
    combined["policy"] = combined["policy"].astype(str).str.strip()

    for col in ("batch_n", "gas_data", "gas_exec", "gas_total", "gas_amort"):
        combined[col] = pd.to_numeric(combined[col], errors="coerce")
    return combined


def filter_ok_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Returns only successful (`status == 'OK'`) benchmark rows."""
    return df[df["status"] == STATUS_OK].copy()


def filter_oom_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Returns rows that hit an Out-Of-Memory or timeout ceiling."""
    return df[df["status"].isin(OOM_STATUS_VALUES)].copy()


def filter_core_prove_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Filters to Stage B (`CoreProve`) rows with `prove_s > 0`, preventing Stage A `ExecOnly`
    zeros from diluting proving-time averages when both modes share one CSV."""
    mode_norm = df["mode"].astype(str).str.strip().str.lower()
    core = df[(mode_norm == MODE_CORE_PROVE.lower()) & (df["prove_s"] > 0.0)].copy()
    if not core.empty:
        return core
    return df[df["prove_s"] > 0.0].copy()


def aggregate_mean_std(
    df: pd.DataFrame,
    group_cols: Sequence[str],
    value_col: str,
) -> pd.DataFrame:
    """Aggregates repeated benchmark runs into `mean`, `std` (0 if single run), and `count`."""
    grouped = (
        df.groupby(list(group_cols), dropna=False)[value_col]
        .agg(["mean", "std", "count"])
        .reset_index()
    )
    grouped["std"] = grouped["std"].fillna(0.0)
    return grouped


def ordered_present_vms(df: pd.DataFrame) -> list[str]:
    """Returns VMs present in `df` in canonical thesis order (`VM_ORDER`), plus any extras."""
    present = set(df["vm"].dropna().unique())
    ordered = [vm for vm in VM_ORDER if vm in present]
    extras = sorted(present - set(VM_ORDER))
    return ordered + extras
