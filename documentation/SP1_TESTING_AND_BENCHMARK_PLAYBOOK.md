# SP1 Live Testing & Real-Data Graph Playbook (Apple M1 8 GB RAM)

> **Purpose:** Step-by-step hands-on guide to compile both isolated SP1 guest ELFs, run real Stage A (`ExecOnly`), Stage B (`CoreProve`), and Stage C (`Groth16`/`PLONK`) benchmarks via `runners/sp1-runner`, collect real CSV data (including macOS peak RAM), and render real publication graphs via `scripts/05_plot_figures.py`.  
> **Companion Docs:** [`context.pdf`](./context.pdf) | [`ARCHITECTURE_AND_METHODOLOGY.md`](./ARCHITECTURE_AND_METHODOLOGY.md) | [`SP1_V6_ISA_METHODOLOGY_NOTE.md`](./SP1_V6_ISA_METHODOLOGY_NOTE.md)

---

## 0. Prerequisites & One-Time Setup

Run all commands from the repository root (`zkvm-test-2/`).

### 0.1 Verify Core Toolchains
```bash
rustc --version        # stable (>= 1.91.1 required by sp1-sdk 6.10.0)
protoc --version       # macOS: brew install protobuf | Linux: sudo apt-get install -y protobuf-compiler
~/.foundry/bin/forge --version
```

### 0.2 Verify Python Plotting Environment (`.venv`)
```bash
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python -m unittest discover -s scripts/tests -v
```

### 0.3 Install the SP1 Toolchain (`sp1up` / `cargo-prove`)
```bash
curl -L https://sp1up.succinct.xyz | bash
export PATH="$HOME/.sp1/bin:$PATH"
sp1up
cargo prove --version
```
> **Version note:** `runners/sp1-runner` targets **`sp1-sdk = "6.10.0"`** and **`sp1-zkvm = "6.10.0"`** (`riscv64im-succinct-zkvm-elf`, KoalaBear). See [`SP1_V6_ISA_METHODOLOGY_NOTE.md`](./SP1_V6_ISA_METHODOLOGY_NOTE.md) for how this relates to the `RV32IM`/BabyBear notation in `context.pdf`.

### 0.4 Pre-Generate Deterministic Input Vectors (`data/`)
```bash
# Fast smoke subset (recommended for your first live test run)
SUITE=smoke ./scripts/01_generate_inputs.sh

# Or full matrix (Stages A, B, and C up to n=1024)
make generate-inputs
```

### 0.5 Build the Release `sp1-runner` Binary Once
```bash
cargo build --release -p sp1-runner
```
Building once upfront avoids recompiling inside benchmark loops and keeps `/usr/bin/time -l` peak RAM measurements strictly isolated to the prover binary (`./target/release/sp1-runner`).

---

## 1. Compile Both Isolated SP1 Guest ELFs

`runners/sp1-runner/src/elf.rs` loads two separate compiled guest binaries depending on `--precompiles`:
- `--precompiles false` → `guest-unpatched` (pure RISC-V ALU execution)
- `--precompiles true` → `guest-precompiled` (SP1 `[patch.crates-io]` syscall-accelerated `sha2` and `tiny-keccak`)

Compile both in release mode:
```bash
(cd runners/sp1-runner/guest-unpatched && cargo prove build --release)
(cd runners/sp1-runner/guest-precompiled && cargo prove build --release)
```

Verify both ELFs exist at the default paths `elf.rs` resolves:
```bash
ls -lh \
  runners/sp1-runner/guest-unpatched/target/elf-compilation/riscv64im-succinct-zkvm-elf/release/sp1-guest-unpatched \
  runners/sp1-runner/guest-precompiled/target/elf-compilation/riscv64im-succinct-zkvm-elf/release/sp1-guest-precompiled
```

> **Custom ELF path override:** If your `cargo prove build` version places the compiled binary in a slightly different `target/` path, export these two environment variables before running `sp1-runner`:
> ```bash
> export SP1_ELF_UNPATCHED="/abs/path/to/sp1-guest-unpatched"
> export SP1_ELF_PRECOMPILED="/abs/path/to/sp1-guest-precompiled"
> ```

---

## 2. Stage A (`ExecOnly`) Sanity Tests Across $W_1$–$W_5$

Stage A runs the RISC-V guest emulator natively in milliseconds (no STARK proving) and verifies:
1. Guest exit code is `0` (no assertion panic in `workloads-core`).
2. Committed public journal bytes match native `workloads_core::execute_workload` bit-for-bit.
3. Both $C_{\text{user}}$ (`cycles_user`) and pure predicate cycles $C_{\text{predicate}}$ (`cycles_predicate`, via SP1's `"predicate"` cycle tracker) are non-zero.

```bash
# W1: Voting (k=4, Policy P2)
./target/release/sp1-runner --workload w1 --batch-n 4 --candidates 4 --policy p2 --mode exec

# W2: Sealed-Bid Auction (b=32, Policy P1 vs P2 — check journal_bytes: 32*16+4=516 vs 36)
./target/release/sp1-runner --workload w2 --batch-n 16 --bits 32 --policy p1 --mode exec
./target/release/sp1-runner --workload w2 --batch-n 16 --bits 32 --policy p2 --mode exec

# W3: Sorted Allowlist (M=64)
./target/release/sp1-runner --workload w3 --batch-n 8 --allowlist-size 64 --policy p2 --mode exec

# W4a (SHA-256) & W4b (Keccak-256): Unpatched vs Precompile-Accelerated
./target/release/sp1-runner --workload w4a --batch-n 4 --depth 8 --policy p2 --mode exec --precompiles false
./target/release/sp1-runner --workload w4a --batch-n 4 --depth 8 --policy p2 --mode exec --precompiles true
./target/release/sp1-runner --workload w4b --batch-n 4 --depth 8 --policy p2-keccak --mode exec --precompiles false
./target/release/sp1-runner --workload w4b --batch-n 4 --depth 8 --policy p2-keccak --mode exec --precompiles true

# W5: Multi-Limb Montgomery Modular Arithmetic (L=256)
./target/release/sp1-runner --workload w5 --batch-n 1 --limb-bits 256 --policy p2 --mode exec
```

### Healthy Output Checklist
- `"status": "OK"` on every run.
- `0 < cycles_predicate < cycles_user` (confirms `"profiling"` cycle-tracker extraction is active and isolates guest deserialization overhead).
- `journal_bytes == 36` under `--policy p2` / `p2-keccak`, and `journal_bytes == 32 * n + 4` under `--policy p1`.
- On `w4a` and `w4b`, `--precompiles true` should show a sharp drop in `cycles_predicate` compared to `--precompiles false`.

---

## 3. Stage B (`CoreProve`) Real Data Collection + macOS Peak RAM

`sp1-runner` leaves `peak_rss_mb = 0.0` by itself because physical Peak Resident Set Size ($M_{\text{peak}}$) must be measured externally by macOS `/usr/bin/time -l` (see `context.pdf` Section 5.4, Listing 5).

Below is a clean, reusable shell helper that:
1. Wraps `./target/release/sp1-runner --mode core` in `/usr/bin/time -l`.
2. Extracts exact `maximum resident set size` (bytes → MiB) from `/tmp/sp1_mem.log`.
3. Injects `peak_rss_mb` into the `RunMetrics` JSON and appends a schema-valid CSV row to `results/sp1_offchain_real.csv`.
4. Records an `"OOM"` row (with `peak_rss_mb = 8192.0`) if the process is killed by macOS memory pressure, so **Graph 5** automatically plots the `SP1 OOM` marker.

### 3.1 Helper Function (Run Once in Your Terminal Session)
```bash
OUT_CSV="results/sp1_offchain_real.csv"
rm -f "$OUT_CSV"

run_sp1_core_measured() {
  local extra_args=("$@")
  local tmp_json="/tmp/sp1_run.json"
  local tmp_mem="/tmp/sp1_mem.log"
  rm -f "$tmp_json" "$tmp_mem"

  /usr/bin/time -l -o "$tmp_mem" \
    ./target/release/sp1-runner "${extra_args[@]}" \
    --mode core --output-json "$tmp_json" >/dev/null
  local exit_code=$?

  .venv/bin/python - "$tmp_json" "$tmp_mem" "$OUT_CSV" "$exit_code" <<'PY'
import csv, json, re, sys
from pathlib import Path

json_path, mem_path, csv_path, exit_code = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
mem_text = mem_path.read_text() if mem_path.exists() else ""
match = re.search(r"(\d+)\s+maximum resident set size", mem_text)
# On macOS BSD /usr/bin/time -l, maximum resident set size is reported in BYTES.
peak_mb = round(int(match.group(1)) / (1024.0 * 1024.0), 2) if match else 0.0

if not json_path.exists():
    print(f"Skipping row (no JSON emitted; exit_code={exit_code}, peak_mb={peak_mb})", file=sys.stderr)
    sys.exit(exit_code)

row = json.loads(json_path.read_text())
row["peak_rss_mb"] = peak_mb if exit_code == 0 else max(peak_mb, 8192.0)
if exit_code != 0 and row.get("status") == "OK":
    row["status"] = "OOM"

header = [
    "vm","workload","batch_n","param_value","policy","hash_alg","precompiles","mode",
    "cycles_user","cycles_predicate","cycles_padded","shards","exec_ms","prove_ms",
    "wrap_ms","verify_ms","core_proof_bytes","evm_proof_bytes","journal_bytes",
    "peak_rss_mb","status",
]
field_map = dict(row)
field_map["precompiles"] = str(row["precompiles_enabled"]).lower()

write_header = not csv_path.exists() or csv_path.stat().st_size == 0
csv_path.parent.mkdir(parents=True, exist_ok=True)
with csv_path.open("a", newline="") as f:
    w = csv.writer(f)
    if write_header:
        w.writerow(header)
    w.writerow([field_map[col] for col in header])

print(f"Recorded {row['workload']} n={row['batch_n']} param={row['param_value']} precomp={row['precompiles_enabled']} -> prove_ms={row['prove_ms']:.1f} peak_rss_mb={row['peak_rss_mb']} status={row['status']}")
sys.exit(exit_code)
PY
}
```

### 3.2 Option A — Fast 5-Minute Real-Data Sweep (Generates Real Graphs 3, 4, 5 & 6)
Use this first to validate end-to-end proving and immediately plot real SP1 graphs:

```bash
# 1. Graph 3 & Graph 5: W2 (b=32) batch sweep (stops cleanly if M1 hits 8 GB OOM)
for n in 1 2 4 8 16; do
  run_sp1_core_measured --workload w2 --batch-n "$n" --bits 32 --policy p2 --precompiles false || break
done

# 2. Graph 4: Range bit-width sensitivity at n=4 (W1 b=1 + W2 b=8..120)
run_sp1_core_measured --workload w1 --batch-n 4 --candidates 1 --policy p2 --precompiles false
for b in 8 16 32 64 96 120; do
  run_sp1_core_measured --workload w2 --batch-n 4 --bits "$b" --policy p2 --precompiles false
done

# 3. Graph 6: W4a unpatched vs precompiled (n=4) + W5 multi-limb BigInt (n=1, L=256..1024)
run_sp1_core_measured --workload w4a --batch-n 4 --depth 8 --policy p2 --precompiles false
run_sp1_core_measured --workload w4a --batch-n 4 --depth 8 --policy p2 --precompiles true
for L in 256 512 1024; do
  run_sp1_core_measured --workload w5 --batch-n 1 --limb-bits "$L" --policy p2 --precompiles false || break
done
```

### 3.3 Option B — Paper-Grade Sweep (`context.pdf` Section 5.4: 1 Warm-Up + 10 Measured Runs)
When collecting final publication numbers (for shaded standard-deviation bands in Graphs 3–5):
- Run 1 unrecorded warm-up call (`./target/release/sp1-runner ... >/dev/null`), then loop `for rep in $(seq 1 10); do run_sp1_core_measured ...; done`.
- Sweep `W2` up to `n in 1 2 4 8 16 32 64` (recording the exact OOM ceiling on M1 8 GB).
- Run `W1`+`W2` bit-width sweep at `batch_n=16` (`--range-batch-n 16`).
- Run `W4a` (`sha256`) and `W4b` (`keccak256`) at `batch_n=8`, and `W5` across `L in 256 512 1024 2048`.

---

## 4. Stage C (`Groth16` / `PLONK`) Wrapping & On-Chain EVM Gas

### 4.1 Free Local Dry-Run (`SP1_PROVER=mock`)
Verify fixture generation (`evm-profiler/proofs/sp1_*.json`) without spending Succinct Network credits:
```bash
SP1_PROVER=mock ./target/release/sp1-runner \
  --workload w2 --batch-n 16 --bits 32 --policy p2 --mode groth16 \
  --output-csv results/sp1_stage_c_mock.csv

cat evm-profiler/proofs/sp1_w2_n16_b32_p2_groth16.json
```

### 4.2 Real BN254 Groth16 / PLONK Wrapping via Succinct Network
Set your Succinct Network key (either `SP1_PRIVATE_KEY` from `.env.example` or `NETWORK_PRIVATE_KEY`):
```bash
export SP1_PROVER=network
export SP1_PRIVATE_KEY="<your-hex-private-key>"

for n in 1 4 16 64; do
  for policy in p1 p2; do
    ./target/release/sp1-runner --workload w2 --batch-n "$n" --bits 32 \
      --policy "$policy" --mode groth16 --output-csv results/sp1_stage_c_real.csv
    ./target/release/sp1-runner --workload w2 --batch-n "$n" --bits 32 \
      --policy "$policy" --mode plonk --output-csv results/sp1_stage_c_real.csv
  done
done
```
Each run exports a Foundry-ready JSON fixture (`vkey`, `publicValues`, `proof` in `0x`-hex) to `evm-profiler/proofs/`.

### 4.3 Feeding On-Chain Gas Data Into Graphs 1 & 2
Once you profile those fixtures in Foundry (`evm-profiler/`), save the gas readings into `results/sp1_evm_gas_real.csv` using the exact 9-column header expected by `scripts/plotting/data_loader.py`:
```csv
vm,proving_system,workload,batch_n,policy,gas_data,gas_exec,gas_total,gas_amort
sp1,groth16,W2,1,RawCommitArray,6320,231500,258820,258820.0
sp1,groth16,W2,1,HashCommit,5900,231400,258300,258300.0
```

---

## 5. Generate Real SP1 Publication Graphs (`scripts/05_plot_figures.py`)

### 5.1 Render Real Off-Chain SP1 Graphs (Graphs 3, 4, 5 & 6)
Match `--range-batch-n` to the batch size you used in Section 3.2 (`4` for the fast 5-minute sweep, or `16` for the paper-grade sweep):
```bash
.venv/bin/python scripts/05_plot_figures.py \
  --offchain-csv results/sp1_offchain_real.csv \
  --graphs 3 4 5 6 \
  --workload W2 \
  --range-batch-n 4 \
  --w4-hash-alg sha256 \
  --out-dir results/figures/sp1_real \
  --formats pdf png
```

### 5.2 Render All 6 Graphs (Once `results/sp1_evm_gas_real.csv` Is Ready)
```bash
.venv/bin/python scripts/05_plot_figures.py \
  --offchain-csv results/sp1_offchain_real.csv \
  --evm-csv results/sp1_evm_gas_real.csv \
  --graphs all \
  --workload W2 \
  --range-batch-n 16 \
  --w4-hash-alg sha256 \
  --out-dir results/figures/sp1_real \
  --formats pdf png
```

### 5.3 Visual Inspection Checklist
Open the generated PNGs in `results/figures/sp1_real/` (vector PDFs are ready for LaTeX `\includegraphics`):
- **`g3_prover_latency_shard_steps.png`**: Flat proving latency plateau while `shards == 1`, followed by discrete step jumps when `shards` increments.
- **`g4_range_bit_width_sensitivity.png`**: Flat SP1 curve through $b \le 64$ (remember SP1 v6 is 64-bit `RV64IM`, stepping only at $b \in \{96, 120\}$) dramatically below the dotted $\Theta(b)$ bit-decomposition reference line.
- **`g5_m1_ram_ceiling_oom.png`**: Peak RAM curve rising toward the dashed red 8 GB M1 ceiling line (with an `SP1 OOM` marker if hit).
- **`g6_precompile_vs_bigint_wall.png`**: Clear drop from `W4 Unpatched` to `W4 Precompiled` on the left panel, contrasted against the steep $\mathcal{O}(k^2)$ log-scale climb from `256-bit` to `1024/2048-bit` on the right panel.

---

## 6. Troubleshooting Cheat Sheet

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `Failed to read SP1 Unpatched guest ELF at '...'` | Guest ELF not built yet, or built to a different `target/` path. | Run `cargo prove build --release` inside `guest-unpatched/` and `guest-precompiled/`, or export `SP1_ELF_UNPATCHED` / `SP1_ELF_PRECOMPILED`. |
| `peak_rss_mb` is `0.0` in CSV | `sp1-runner` does not self-report OS RSS; `/usr/bin/time -l` measures it externally. | Use the `run_sp1_core_measured` wrapper in Section 3.1. |
| `Graph 5 requires rows with peak_rss_mb > 0` | CSV only contains raw `sp1-runner` rows without `/usr/bin/time -l` RSS values. | Re-run Stage B via `run_sp1_core_measured` so `peak_rss_mb` is populated. |
| `SP1 network prover requires NETWORK_PRIVATE_KEY or SP1_PRIVATE_KEY` | `SP1_PROVER=network` set without credentials. | Export `SP1_PRIVATE_KEY` (or use `SP1_PROVER=mock` for free dry-runs). |
| `Could not find protoc` during `cargo build` | Missing Protobuf compiler for `sp1-prover-types`. | Run `brew install protobuf` (macOS) or `sudo apt-get install -y protobuf-compiler` (Linux). |
| Matplotlib font-cache warning on headless runs | Default `~/.matplotlib` not writable in restricted shells. | Export `MPLCONFIGDIR=/tmp/mpl_cache` before running `05_plot_figures.py`. |
