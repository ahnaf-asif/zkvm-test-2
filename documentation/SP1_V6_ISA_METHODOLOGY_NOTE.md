# Methodology Note: SP1 v6 (`RV64IM` / KoalaBear) vs. Blueprint (`RV32IM` / BabyBear)

> **Status:** Active discrepancy to resolve or document before final thesis write-up  
> **Introduced in:** Branch `issue-2` (`sp1-sdk = "6.10.0"`, `sp1-zkvm = "6.10.0"`)  
> **Reference Blueprint:** [`context.pdf`](./context.pdf) (Table 1, Section 3.1, Section 6.2–6.3, Table 3)

---

## 1. Summary of the Discrepancy

The Test Run #2 blueprint ([`context.pdf`](./context.pdf)) describes SP1 based on the **SP1 v4/v5** architecture (`RV32IM` 32-bit RISC-V ISA over the **BabyBear** prime field, $p = 2^{31} - 2^{27} + 1$).

However, the current implementation in `runners/sp1-runner/` uses **SP1 v6 (`6.10.0` — SP1 Hypercube)**, which made two architectural upgrades:

| Dimension | `context.pdf` Blueprint (SP1 v4/v5) | Implemented `sp1-runner` (SP1 v6.10.0) |
| :--- | :--- | :--- |
| **Target ISA** | `RV32IM` (32-bit registers) | **`RV64IM`** (`riscv64im-succinct-zkvm-elf`, 64-bit registers) |
| **Base Finite Field** | BabyBear ($2^{31} - 2^{27} + 1$) | **KoalaBear** ($2^{31} - 2^{24} + 1$) |
| **Core Proof System** | Plonky3 FRI-STARK | Plonky3 / Slop Hypercube STARK |
| **Public Journal & EVM Output** | Identical (`32n + 4` B for $\mathcal{P}_1$, `36` B for $\mathcal{P}_2$, BN254 Groth16/PLONK) | **Unchanged** (bit-identical journals and BN254 EVM verifiers) |

**Important:** This is **not a code bug**. `crates/workloads-core` uses explicit fixed-width types (`u8`, `u32`, `u64`, `[u8; 32]`) and commits little-endian `u32` counts, so all five workloads ($W_1$–$W_5$) compile cleanly and produce **bit-for-bit identical public journals** on both `RV32IM` and `RV64IM`. The impact is purely **methodological**—how you interpret and present SP1's cycle counts and proving times alongside the other four zkVMs (RISC Zero, Pico, Jolt, Nexus), which target 32-bit `RV32I`/`RV32IM`.

---

## 2. Workload-by-Workload Impact on Benchmarks

### $W_1$ — Binary & One-Hot Ballot Validation (`voting.rs`)
- **Impact:** **Minimal.**
- Operates on `u8` ballot bits and `SHA-256` (32-bit operations). Cycle counts remain directly comparable, though 64-bit pointer/loop indexing (`LD`/`SD` vs. `LW`/`SW`) introduces minor constant-factor differences.

### $W_2$ — Sealed-Bid Auction Range Proofs (`auction.rs`)
- **Impact:** **High (directly affects Graph 4 and Section 6.3 Claim #3).**
- `context.pdf` (p. 5 & p. 15) predicts:
  - $b \in \{8, 16, 32\}$: single-word `SLTU` comparison (flat).
  - $b = 64$: **two-word (`u64`) register pair** step.
  - $b \in \{96, 120\}$: **four-word** step.
- **What actually happens on SP1 v6 (`RV64IM`):**
  - Because `RV64IM` has native 64-bit registers, $b \in \{8, 16, 32, \mathbf{64}\}$ all execute in a **single-register 64-bit `SLTU`** (no step at $b = 64$!).
  - $b \in \{96, 120\}$ executes in **two 64-bit registers** instead of four 32-bit registers.
- **Paper implication:** SP1 v6 will show an even flatter curve on **Graph 4** than `RV32IM` VMs. You must note that the absence of a $b = 64$ step on SP1 is due to its native 64-bit `RV64IM` ISA.

### $W_3$ — Sorted Allowlist Set-Membership (`allowlist.rs`)
- **Impact:** **Moderate.**
- Participant IDs and allowlist entries are `u64`. On `RV32IM` VMs, each `u64` comparison in binary search requires two 32-bit loads (`LW`) and a multi-instruction carry/borrow compare; on SP1 v6 (`RV64IM`), each entry is loaded in a single `LD` and compared in one `BLTU`/`BEQ`.
- **Paper implication:** SP1 v6 will execute fewer instructions per binary-search step than 32-bit VMs; frame this as a **64-bit vs. 32-bit ISA advantage** rather than purely a memory-table advantage.

### $W_4$ — Merkle State Proofs (`hashing.rs`: $W_{4a}$ SHA-256 vs. $W_{4b}$ Keccak-256)
- **Impact:** **High on unpatched $W_{4b}$ (Keccak-256); Low on precompiled $W_4$.**
- **$W_{4a}$ (SHA-256, 32-bit words):** Minimal ISA effect; precompile speedup (`guest-unpatched` vs. `guest-precompiled`) remains valid.
- **$W_{4b}$ (Keccak-256, 64-bit lanes):** In **unpatched** mode, `context.pdf` (p. 6) expects 64-bit Keccak lanes to suffer a heavy 32-bit register-splitting penalty. On SP1 v6 (`RV64IM`), 64-bit lane `XOR`/rotations run natively on 64-bit registers, so unpatched Keccak-256 will be substantially cheaper in cycles on SP1 v6 than on `RV32IM` VMs (and the relative unpatched-to-precompiled speedup ratio on SP1 will be smaller than on `RV32IM`, though still large).

### $W_5$ — Fixed-Limb Multi-Precision Modular Arithmetic (`bigint_mod.rs`)
- **Impact:** **Moderate (preserves $\mathcal{O}(k^2)$ / $\mathcal{O}(k^3)$ scaling, lowers constant factor).**
- `bigint_mod.rs` explicitly uses `[u32; k]` limbs (`k = 8..64`) and `u32 * u32 -> u64` carry propagation.
- Because the limb count $k$ is fixed in Rust, the **asymptotic scaling** from $L = 256$ ($k = 8$) to $L = 2048$ ($k = 64$) is **strictly preserved** ($64\times$ per reduction, $512\times$ per full exponentiation).
- However, the inner `u64` accumulator (`t = prod + a[i]*b[j] + carry`) executes natively in a single 64-bit register on `RV64IM` instead of a 32-bit register pair on `RV32IM`, reducing SP1's cycle constant factor relative to 32-bit VMs.

---

## 3. Impact on the Six Publication Figures & Claims

| Figure / Claim in `context.pdf` | Affected? | What Changes |
| :--- | :--- | :--- |
| **Graph 1 & 2** (On-Chain EVM Gas $\mathcal{P}_1$ vs. $\mathcal{P}_2$, Amortized Gas) | **No** | On-chain BN254 Groth16/PLONK verification and EIP-2028 calldata math (Equation 6) depend only on journal bytes and BN254 pairing, not guest ISA. |
| **Graph 3** (Prover Latency & Shard Step-Functions) | **Minor** | Step-function shape (Equation 7) still holds; SP1 v6 uses KoalaBear + Hypercube sharding (`HEIGHT_THRESHOLD = 1 << 22`, `ELEMENT_THRESHOLD`) rather than v4 BabyBear shard thresholds. |
| **Graph 4** (Range Bit-Width Sensitivity $b \in \{1..120\}$) | **Yes** | SP1 v6 stays flat through $b = 64$ (only stepping at $b > 64$), whereas `RV32IM` VMs step at $b = 64$ and again at $b > 64$. |
| **Graph 5** (8 GB M1 RAM Ceiling) | **No** | Still measures exact SP1 v6 local M1 peak RSS ($M_{\text{peak}}$) and OOM boundary. |
| **Graph 6** (Precompile $W_4$ vs. BigInt $W_5$) | **Moderate** | Unpatched $W_{4b}$ (Keccak-256) and $W_5$ have lower constant-factor cycle counts on `RV64IM` than on `RV32IM`, while the $W_4$-vs-$W_5$ cliff remains pronounced. |

---

## 4. Two Ways to Resolve This (Decision Guide)

You do **not** need to decide immediately—you can collect SP1 v6 data first and choose later. Here are the two clean paths:

### Option A: Keep SP1 v6 (`6.10.0`, `RV64IM` / KoalaBear) & Update the Paper *(Recommended)*
- **Why it is strong academically:** Reviewers in late 2026 will expect the latest production SP1 release (v6 Hypercube) rather than a deprecated v4 release. In fact, contrasting an **`RV64IM` zkVM (SP1 v6)** against **`RV32IM` / `RV32I` zkVMs (RISC Zero, Pico, Jolt, Nexus)** adds an extra empirical finding on **32-bit vs. 64-bit guest ISA effects** on `u64` auctions ($W_2$), `u64` allowlists ($W_3$), and 64-bit Keccak-256 ($W_{4b}$).
- **What to update in the thesis / `context.pdf`:**
  1. **Table 1 (p. 4)**: Update SP1's row from `RV32IM + Precompiles` / `Plonky3 FRI-STARK (BabyBear)` to **`RV64IM + Precompiles`** / **`Plonky3 Hypercube STARK (KoalaBear)`** (and note the exact crate version `sp1-sdk 6.10.0`).
  2. **Abstract & Section 1.1 / 2**: Change "all five target 32-bit RISC-V (`RV32I`/`RV32IM`)" to "all five target open RISC-V ISAs (`RV32I`/`RV32IM` and `RV64IM`)".
  3. **Section 3.1 ($W_2$ & $W_{4b}$) & Section 6.3 (Claim #3)**: Note that while `RV32IM` guests split 64-bit values across two registers at $b = 64$, SP1 v6 (`RV64IM`) handles $b \le 64$ in a single register and splits at $b \in \{96, 120\}$.
  4. **Section 4.1 / Methodology**: Clarify that cycle counts ($C_{\text{user}}, C_{\text{predicate}}$) are **ISA-dependent** (so cross-VM raw cycle comparisons must always be paired with wall-clock proving time $T_{\text{core}}$, memory $M_{\text{peak}}$, and proof size $\pi$).

### Option B: Downgrade `sp1-runner` to SP1 v4/v5 (`RV32IM` / BabyBear)
- **When to choose this:** Only if your supervisor strictly requires all five zkVMs to share a **32-bit `RV32I`/`RV32IM`** instruction set so raw RISC-V instruction counts are strictly 32-bit across every VM.
- **What would change in code:**
  1. Pin `sp1-sdk`, `sp1-zkvm`, and `[patch.crates-io]` tags in `runners/sp1-runner/` to SP1 v4.x or v5.x (`riscv32im-succinct-zkvm-elf`).
  2. Update `ELF_TARGET_TRIPLE` in [`runners/sp1-runner/src/constants.rs`](../runners/sp1-runner/src/constants.rs) to `"riscv32im-succinct-zkvm-elf"`.
  3. Adjust `sp1-runner`'s host calls from SP1 v6's async `ProverClient::builder()...await` API back to SP1 v4/v5's synchronous `ProverClient::from_env()` / `.run()` API.
  4. Install the matching SP1 v4/v5 toolchain via `sp1up --version <tag>`.
