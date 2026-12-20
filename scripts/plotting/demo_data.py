"""Deterministic synthetic dataset generator for `--demo` visual inspection.

Follows the exact analytical crossover equations from `documentation/context.pdf`
(Section 6.3, Equations 5-7, and Table 3) so all six figures can be previewed and
verified end-to-end before all five zkVM hardware sweeps complete.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .constants import (
    BIGINT_LIMB_BITS,
    BIT_WIDTH_SERIES,
    EVM_BASE_TX_GAS,
    EXPECTED_P1_SHA256_SLOPE_GAS,
    M1_RAM_CEILING_GB,
    MIB_PER_GIB,
    MS_PER_SECOND,
    STATUS_OK,
    STATUS_OOM,
    VM_ORDER,
)

DEMO_SEED: int = 20261111
DEMO_REPETITIONS: int = 5
DEMO_EVM_BATCHES: tuple[int, ...] = (1, 4, 16, 64, 256)
DEMO_CORE_BATCHES: tuple[int, ...] = (1, 2, 4, 8, 16, 32, 64)
DEMO_P2_CALLDATA_GAS: int = 5_900
DEMO_P2_EXEC_OVERHEAD_GAS: int = 12_000
DEMO_P1_BASE_DATA_GAS: int = 5_400
DEMO_JOURNAL_P2_BYTES: int = 36
DEMO_COMMIT_ITEM_BYTES: int = 32
DEMO_COUNT_BYTES: int = 4
DEMO_NOISE_SCALE: float = 0.035

# Pairing verification baselines aligned with context.pdf Table 3 (p. 15)
DEMO_PAIRING_GAS: dict[tuple[str, str], int] = {
    ("sp1", "groth16"): 218_000,
    ("sp1", "plonk"): 332_000,
    ("risc0", "groth16"): 245_000,
    ("pico", "groth16"): 234_000,
}

# Off-chain prover latency & shard parameters (Equation 7: T_setup + tau * ceil((C_base + n*c)/S))
DEMO_PROVER_PARAMS: dict[str, dict[str, float]] = {
    "sp1": {
        "setup_s": 1.1,
        "tau_shard_s": 2.4,
        "c_base": 18_000.0,
        "c_item": 4_200.0,
        "shard_size": 131_072.0,
        "ram_base_gb": 1.4,
        "ram_per_n_gb": 0.075,
        "oom_n": 128.0,
        "w4_unpatched_ms": 1_850.0,
        "w4_precomp_ms": 260.0,
        "w5_base_ms": 950.0,
    },
    "risc0": {
        "setup_s": 1.6,
        "tau_shard_s": 3.1,
        "c_base": 32_768.0,
        "c_item": 4_800.0,
        "shard_size": 131_072.0,
        "ram_base_gb": 1.8,
        "ram_per_n_gb": 0.088,
        "oom_n": 128.0,
        "w4_unpatched_ms": 2_200.0,
        "w4_precomp_ms": 340.0,
        "w5_base_ms": 1_150.0,
    },
    "pico": {
        "setup_s": 0.9,
        "tau_shard_s": 2.0,
        "c_base": 14_000.0,
        "c_item": 4_100.0,
        "shard_size": 131_072.0,
        "ram_base_gb": 1.6,
        "ram_per_n_gb": 0.11,
        "oom_n": 64.0,
        "w4_unpatched_ms": 1_650.0,
        "w4_precomp_ms": 290.0,
        "w5_base_ms": 900.0,
    },
    "jolt": {
        "setup_s": 2.1,
        "tau_shard_s": 3.6,
        "c_base": 20_000.0,
        "c_item": 5_200.0,
        "shard_size": 131_072.0,
        "ram_base_gb": 2.9,
        "ram_per_n_gb": 0.21,
        "oom_n": 32.0,
        "w4_unpatched_ms": 2_900.0,
        "w4_precomp_ms": 2_900.0,
        "w5_base_ms": 1_420.0,
    },
    "nexus": {
        "setup_s": 2.5,
        "tau_shard_s": 2.8,
        "c_base": 26_258.0,
        "c_item": 5_000.0,
        "shard_size": 131_072.0,
        "ram_base_gb": 1.2,
        "ram_per_n_gb": 0.055,
        "oom_n": 128.0,
        "w4_unpatched_ms": 2_600.0,
        "w4_precomp_ms": 2_600.0,
        "w5_base_ms": 1_300.0,
    },
}


def generate_demo_evm_df() -> pd.DataFrame:
    """Generates synthetic Stage D EVM gas rows following Equations 5 & 6."""
    rows: list[dict[str, object]] = []
    for (vm, system), pairing_gas in DEMO_PAIRING_GAS.items():
        for batch_n in DEMO_EVM_BATCHES:
            # Policy P1 (RawCommitArray + SHA-256)
            p1_extra = int(round(EXPECTED_P1_SHA256_SLOPE_GAS * (batch_n - 1)))
            gas_data_p1 = DEMO_P1_BASE_DATA_GAS + int(round(510.5 * batch_n))
            gas_exec_p1 = pairing_gas + DEMO_P2_EXEC_OVERHEAD_GAS + int(round(12.0 * batch_n))
            gas_total_p1 = EVM_BASE_TX_GAS + gas_data_p1 + gas_exec_p1
            rows.append(
                {
                    "vm": vm,
                    "proving_system": system,
                    "workload": "W2",
                    "batch_n": batch_n,
                    "policy": "RawCommitArray",
                    "gas_data": gas_data_p1,
                    "gas_exec": gas_exec_p1,
                    "gas_total": gas_total_p1,
                    "gas_amort": gas_total_p1 / float(batch_n),
                }
            )
            # Policy P2 (HashCommit O(1))
            gas_total_p2 = gas_total_p1 - p1_extra
            gas_exec_p2 = gas_total_p2 - EVM_BASE_TX_GAS - DEMO_P2_CALLDATA_GAS
            rows.append(
                {
                    "vm": vm,
                    "proving_system": system,
                    "workload": "W2",
                    "batch_n": batch_n,
                    "policy": "HashCommit",
                    "gas_data": DEMO_P2_CALLDATA_GAS,
                    "gas_exec": gas_exec_p2,
                    "gas_total": gas_total_p2,
                    "gas_amort": gas_total_p2 / float(batch_n),
                }
            )
    return pd.DataFrame(rows)


def _bit_width_multiplier(vm: str, bit_width: int) -> float:
    """Models RV32IM vs SP1 v6 RV64IM bit-width step behavior (context.pdf & ISA note)."""
    if bit_width <= 32:
        return 1.0
    if bit_width == 64:
        return 1.02 if vm == "sp1" else 1.18
    return 1.18 if vm == "sp1" else 1.42


def generate_demo_offchain_df() -> pd.DataFrame:
    """Generates synthetic Stage B off-chain RunMetrics rows for Graphs 3-6."""
    rng = np.random.default_rng(DEMO_SEED)
    rows: list[dict[str, object]] = []

    # 1. W2 batch sweep for Graphs 3 (Prover latency + shard steps) & 5 (M1 RAM ceiling)
    for vm in VM_ORDER:
        cfg = DEMO_PROVER_PARAMS[vm]
        for batch_n in DEMO_CORE_BATCHES:
            hit_oom = batch_n >= int(cfg["oom_n"])
            if hit_oom:
                rows.append(
                    _make_row(
                        vm=vm,
                        workload="W2",
                        batch_n=batch_n,
                        param_value=32,
                        precompiles=False,
                        cycles_user=0,
                        shards=0,
                        prove_ms=0.0,
                        peak_rss_mb=M1_RAM_CEILING_GB * MIB_PER_GIB,
                        status=STATUS_OOM,
                    )
                )
                break

            cycles_user = int(cfg["c_base"] + batch_n * cfg["c_item"])
            shards = int(math.ceil(cycles_user / cfg["shard_size"]))
            base_prove_s = cfg["setup_s"] + cfg["tau_shard_s"] * shards
            ram_gb = min(
                M1_RAM_CEILING_GB - 0.15,
                cfg["ram_base_gb"] + cfg["ram_per_n_gb"] * batch_n,
            )
            for _ in range(DEMO_REPETITIONS):
                jitter = float(rng.normal(1.0, DEMO_NOISE_SCALE))
                rows.append(
                    _make_row(
                        vm=vm,
                        workload="W2",
                        batch_n=batch_n,
                        param_value=32,
                        precompiles=False,
                        cycles_user=cycles_user,
                        shards=shards,
                        prove_ms=max(100.0, base_prove_s * jitter * MS_PER_SECOND),
                        peak_rss_mb=ram_gb * MIB_PER_GIB,
                        status=STATUS_OK,
                    )
                )

    # 2. Range bit-width sweep (W1 b=1 + W2 b=8..120) at batch_n=16 for Graph 4
    sweep_batch_n = 16
    for vm in VM_ORDER:
        cfg = DEMO_PROVER_PARAMS[vm]
        base_cycles = cfg["c_base"] + sweep_batch_n * cfg["c_item"]
        for bit_width in BIT_WIDTH_SERIES:
            mult = _bit_width_multiplier(vm, bit_width)
            cycles_user = int(base_cycles * mult)
            workload = "W1" if bit_width == 1 else "W2"
            prove_ms = (cfg["setup_s"] + cfg["tau_shard_s"] * mult) * MS_PER_SECOND
            ram_gb = min(
                M1_RAM_CEILING_GB - 0.15,
                cfg["ram_base_gb"] + cfg["ram_per_n_gb"] * sweep_batch_n,
            )
            rows.append(
                _make_row(
                    vm=vm,
                    workload=workload,
                    batch_n=sweep_batch_n,
                    param_value=bit_width,
                    precompiles=False,
                    cycles_user=cycles_user,
                    shards=max(1, int(math.ceil(cycles_user / cfg["shard_size"]))),
                    prove_ms=prove_ms,
                    peak_rss_mb=ram_gb * MIB_PER_GIB,
                    status=STATUS_OK,
                )
            )

    # 3. W4 (unpatched vs precompiled) and W5 (256..2048-bit) for Graph 6
    for vm in VM_ORDER:
        cfg = DEMO_PROVER_PARAMS[vm]
        for precompiles, latency_key in (
            (False, "w4_unpatched_ms"),
            (True, "w4_precomp_ms"),
        ):
            cycles_w4 = int(cfg[latency_key] * 120.0)
            rows.append(
                _make_row(
                    vm=vm,
                    workload="W4",
                    batch_n=8,
                    param_value=8,
                    precompiles=precompiles,
                    cycles_user=cycles_w4,
                    shards=max(1, int(math.ceil(cycles_w4 / cfg["shard_size"]))),
                    prove_ms=cfg[latency_key],
                    peak_rss_mb=(cfg["ram_base_gb"] + 0.8) * MIB_PER_GIB,
                    status=STATUS_OK,
                )
            )

        for limb_bits in BIGINT_LIMB_BITS:
            scale_factor = (limb_bits / float(BIGINT_LIMB_BITS[0])) ** 2
            prove_ms = cfg["w5_base_ms"] * scale_factor
            cycles_w5 = int(prove_ms * 140.0)
            rows.append(
                _make_row(
                    vm=vm,
                    workload="W5",
                    batch_n=1,
                    param_value=limb_bits,
                    precompiles=False,
                    cycles_user=cycles_w5,
                    shards=max(1, int(math.ceil(cycles_w5 / cfg["shard_size"]))),
                    prove_ms=prove_ms,
                    peak_rss_mb=(cfg["ram_base_gb"] + 1.0) * MIB_PER_GIB,
                    status=STATUS_OK,
                )
            )

    df = pd.DataFrame(rows)
    df["prove_s"] = df["prove_ms"] / MS_PER_SECOND
    df["peak_rss_gb"] = df["peak_rss_mb"] / MIB_PER_GIB
    return df


def _make_row(
    vm: str,
    workload: str,
    batch_n: int,
    param_value: int,
    precompiles: bool,
    cycles_user: int,
    shards: int,
    prove_ms: float,
    peak_rss_mb: float,
    status: str,
) -> dict[str, object]:
    """Constructs a single RunMetrics-compliant synthetic row."""
    padded = int(2 ** math.ceil(math.log2(max(cycles_user, 1)))) if cycles_user > 0 else 0
    return {
        "vm": vm,
        "workload": workload,
        "batch_n": batch_n,
        "param_value": param_value,
        "policy": "HashCommit",
        "hash_alg": "Sha256",
        "precompiles": precompiles,
        "mode": "CoreProve",
        "cycles_user": cycles_user,
        "cycles_predicate": int(cycles_user * 0.85),
        "cycles_padded": padded,
        "shards": shards,
        "exec_ms": max(1.0, prove_ms * 0.01),
        "prove_ms": prove_ms,
        "wrap_ms": 0.0,
        "verify_ms": 15.0 if status == STATUS_OK else 0.0,
        "core_proof_bytes": 420_000 if status == STATUS_OK else 0,
        "evm_proof_bytes": 0,
        "journal_bytes": DEMO_JOURNAL_P2_BYTES
        if status == STATUS_OK
        else DEMO_COMMIT_ITEM_BYTES * batch_n + DEMO_COUNT_BYTES,
        "peak_rss_mb": peak_rss_mb,
        "status": status,
    }
