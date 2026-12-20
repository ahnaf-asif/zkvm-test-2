"""Named constants for the figures4papers-styled Test Run #2 visualization layer.

All palette hex values, typography/export settings, CSV column names, workload
labels, and hardware thresholds are centralized here so zero magic numbers appear
in plotting or data-loading modules.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# figures4papers semantic palette (scientific-figure-making/references/api.md)
# ---------------------------------------------------------------------------
PALETTE: dict[str, str] = {
    "blue_main": "#0F4D92",
    "blue_secondary": "#3775BA",
    "green_1": "#DDF3DE",
    "green_2": "#AADCA9",
    "green_3": "#8BCF8B",
    "red_1": "#F6CFCB",
    "red_2": "#E9A6A1",
    "red_strong": "#B64342",
    "neutral": "#CFCECE",
    "neutral_dark": "#4D4D4D",
    "highlight": "#FFD700",
    "teal": "#42949E",
    "violet": "#9A4D8E",
}

DEFAULT_COLORS: tuple[str, ...] = (
    PALETTE["blue_main"],
    PALETTE["green_3"],
    PALETTE["red_strong"],
    PALETTE["teal"],
    PALETTE["violet"],
    PALETTE["neutral"],
)

# ---------------------------------------------------------------------------
# Typography, geometry, and export defaults (design-theory.md)
# ---------------------------------------------------------------------------
DEFAULT_FONT_FAMILY: tuple[str, ...] = (
    "Arial",
    "Helvetica",
    "DejaVu Sans",
    "sans-serif",
)
COMPACT_FONT_SIZE: int = 15
BAR_PANEL_FONT_SIZE: int = 16
ANNOTATION_FONT_SIZE: int = 11
COMPACT_AXES_LINEWIDTH: float = 2.0
BAR_AXES_LINEWIDTH: float = 2.5
DEFAULT_LINE_WIDTH: float = 2.5
DASHED_LINE_WIDTH: float = 2.2
MARKER_SIZE: float = 7.0
OOM_MARKER_SIZE: float = 110.0
SHADOW_ALPHA: float = 0.18
GRID_ALPHA: float = 0.25
BAR_EDGE_COLOR: str = "#1A1A1A"
BAR_EDGE_LINEWIDTH: float = 1.5
BAR_GROUP_WIDTH: float = 0.80
BAR_LABEL_PADDING: float = 3.0
DEFAULT_DPI: int = 300
DEFAULT_TIGHT_PAD: float = 1.5
DEFAULT_SAVE_PAD_INCHES: float = 0.06
DEFAULT_EXPORT_FORMATS: tuple[str, ...] = ("pdf", "png")
SUPPORTED_EXPORT_FORMATS: frozenset[str] = frozenset(
    {"pdf", "svg", "eps", "png", "jpg", "jpeg", "tif", "tiff"}
)
VECTOR_SVG_FONTTYPE: str = "none"
WHITE_FACECOLOR: str = "white"

# Standard figure dimensions (width_in, height_in)
SINGLE_PANEL_FIGSIZE: tuple[float, float] = (9.5, 5.8)
DUAL_PANEL_FIGSIZE: tuple[float, float] = (14.5, 5.6)
WIDE_BAR_FIGSIZE: tuple[float, float] = (15.0, 6.2)

# ---------------------------------------------------------------------------
# zkVM ordering, labels, and print-safe visual encodings
# ---------------------------------------------------------------------------
VM_ORDER: tuple[str, ...] = ("sp1", "risc0", "pico", "jolt", "nexus")

VM_DISPLAY_NAMES: dict[str, str] = {
    "sp1": "SP1",
    "risc0": "RISC Zero",
    "pico": "Pico",
    "jolt": "Jolt",
    "nexus": "Nexus",
}

VM_COLORS: dict[str, str] = {
    "sp1": PALETTE["blue_main"],
    "risc0": PALETTE["green_3"],
    "pico": PALETTE["teal"],
    "jolt": PALETTE["violet"],
    "nexus": PALETTE["red_strong"],
}

VM_MARKERS: dict[str, str] = {
    "sp1": "o",
    "risc0": "s",
    "pico": "^",
    "jolt": "D",
    "nexus": "P",
}

VM_HATCHES: dict[str, str] = {
    "sp1": "",
    "risc0": "//",
    "pico": "\\\\",
    "jolt": "..",
    "nexus": "xx",
}

EVM_SERIES_COLORS: dict[tuple[str, str], str] = {
    ("sp1", "groth16"): PALETTE["blue_main"],
    ("sp1", "plonk"): PALETTE["blue_secondary"],
    ("risc0", "groth16"): PALETTE["green_3"],
    ("pico", "groth16"): PALETTE["teal"],
}

EVM_SERIES_MARKERS: dict[tuple[str, str], str] = {
    ("sp1", "groth16"): "o",
    ("sp1", "plonk"): "v",
    ("risc0", "groth16"): "s",
    ("pico", "groth16"): "^",
}

POLICY_LINESTYLES: dict[str, str] = {
    "RawCommitArray": "-",
    "HashCommit": "--",
    "HashCommitKeccak": ":",
}

POLICY_LABELS: dict[str, str] = {
    "RawCommitArray": "P1 (RawCommitArray)",
    "HashCommit": "P2 (HashCommit)",
    "HashCommitKeccak": "P2k (HashCommitKeccak)",
}

# ---------------------------------------------------------------------------
# Canonical CSV schemas (matching crates/bench-common/src/metrics.rs)
# ---------------------------------------------------------------------------
OFFCHAIN_REQUIRED_COLUMNS: tuple[str, ...] = (
    "vm",
    "workload",
    "batch_n",
    "param_value",
    "policy",
    "hash_alg",
    "precompiles",
    "mode",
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
    "status",
)

EVM_REQUIRED_COLUMNS: tuple[str, ...] = (
    "vm",
    "proving_system",
    "workload",
    "batch_n",
    "policy",
    "gas_data",
    "gas_exec",
    "gas_total",
    "gas_amort",
)

STATUS_OK: str = "OK"
STATUS_OOM: str = "OOM"
STATUS_OOM_OR_TIMEOUT: str = "OOM_OR_TIMEOUT"
OOM_STATUS_VALUES: frozenset[str] = frozenset({STATUS_OOM, STATUS_OOM_OR_TIMEOUT})
MODE_CORE_PROVE: str = "CoreProve"
DEFAULT_BATCH_WORKLOAD: str = "W2"
DEFAULT_RANGE_BATCH_N: int = 16
HASH_ALG_ALL: str = "all"
SUPPORTED_W4_HASH_ALGS: tuple[str, ...] = ("all", "sha256", "keccak256")

# ---------------------------------------------------------------------------
# Experimental domain constants (documentation/context.pdf)
# ---------------------------------------------------------------------------
M1_RAM_CEILING_GB: float = 8.0
MIB_PER_GIB: float = 1024.0
MS_PER_SECOND: float = 1000.0
EVM_BASE_TX_GAS: int = 21_000
EXPECTED_P1_KECCAK_SLOPE_GAS: float = 516.5
EXPECTED_P1_SHA256_SLOPE_GAS: float = 522.5
BIT_WIDTH_SERIES: tuple[int, ...] = (1, 8, 16, 32, 64, 96, 120)
DEFAULT_W2_BIT_WIDTH: int = 32
BIGINT_LIMB_BITS: tuple[int, ...] = (256, 512, 1024, 2048)
BITS_PER_U32_LIMB: int = 32

# Output figure basenames (Graphs 1..6 in context.pdf Section 6.2)
GRAPH_FILENAMES: dict[int, str] = {
    1: "g1_evm_gas_p1_vs_p2",
    2: "g2_amortized_gas_per_input",
    3: "g3_prover_latency_shard_steps",
    4: "g4_range_bit_width_sensitivity",
    5: "g5_m1_ram_ceiling_oom",
    6: "g6_precompile_vs_bigint_wall",
}

DEFAULT_OUT_DIR: str = "results/figures"
ALL_GRAPH_IDS: tuple[int, ...] = (1, 2, 3, 4, 5, 6)
