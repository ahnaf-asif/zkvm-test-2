//! Named constants for the SP1 host runner.
//!
//! Centralizes all identifiers, environment variable names, and target path
//! segments so no magic literals appear across runner modules.

/// Canonical VM identifier emitted into `RunMetrics::vm`.
pub const VM_NAME: &str = "sp1";

/// Cycle-tracker report label emitted by both SP1 guests around `execute_workload`.
pub const CYCLE_TRACKER_PREDICATE_LABEL: &str = "predicate";

/// `RunMetrics::status` value indicating successful execution.
pub const STATUS_OK: &str = "OK";

/// `RunMetrics::status` value indicating an execution, proving, or configuration failure.
pub const STATUS_ERROR: &str = "ERROR";

/// `RunMetrics::status` value indicating an out-of-memory failure.
pub const STATUS_OOM: &str = "OOM";

/// `RunMetrics::status` value indicating a timeout failure.
pub const STATUS_TIMEOUT: &str = "TIMEOUT";

/// Guest exit code indicating normal termination in `ExecutionReport::exit_code`.
pub const GUEST_EXIT_SUCCESS: u64 = 0;

/// Zero cycle count placeholder for failed or empty traces.
pub const ZERO_CYCLES: u64 = 0;

/// Zero shard count placeholder for failed or empty traces.
pub const ZERO_SHARDS: u32 = 0;

/// Increment added to full shard count when a partial trailing shard is present.
pub const PARTIAL_SHARD_INCREMENT: u64 = 1;

/// Zero journal byte length placeholder for failed runs that produced no public journal.
pub const ZERO_JOURNAL_BYTES: usize = 0;

/// Environment variable overriding the compiled unpatched SP1 guest ELF path.
pub const ENV_ELF_UNPATCHED: &str = "SP1_ELF_UNPATCHED";

/// Environment variable overriding the compiled precompiled SP1 guest ELF path.
pub const ENV_ELF_PRECOMPILED: &str = "SP1_ELF_PRECOMPILED";

/// Subdirectory created by `sp1-build` / `cargo prove build` inside a guest `target/`.
pub const ELF_TARGET_SUBDIR: &str = "elf-compilation";

/// Target triple used by SP1 v6 (`sp1_build::DEFAULT_TARGET`).
pub const ELF_TARGET_TRIPLE: &str = "riscv64im-succinct-zkvm-elf";

/// Cargo profile subdirectory for compiled release guest ELFs.
pub const ELF_PROFILE_SUBDIR: &str = "release";

/// Standard Cargo target directory name under each isolated guest workspace.
pub const CARGO_TARGET_DIR_NAME: &str = "target";

/// Directory name of the unpatched SP1 guest workspace under `runners/sp1-runner/`.
pub const GUEST_UNPATCHED_DIR: &str = "guest-unpatched";

/// Compiled binary name of the unpatched SP1 guest crate.
pub const GUEST_UNPATCHED_BIN: &str = "sp1-guest-unpatched";

/// Directory name of the precompiled SP1 guest workspace under `runners/sp1-runner/`.
pub const GUEST_PRECOMPILED_DIR: &str = "guest-precompiled";

/// Compiled binary name of the precompiled SP1 guest crate.
pub const GUEST_PRECOMPILED_BIN: &str = "sp1-guest-precompiled";

/// Environment variable selecting the SP1 prover backend (`cpu`, `network`, `hosted`, `mock`).
pub const ENV_SP1_PROVER: &str = "SP1_PROVER";

/// `SP1_PROVER` value selecting the Succinct Prover Network backend.
pub const SP1_PROVER_NETWORK: &str = "network";

/// `SP1_PROVER` value selecting a hosted Succinct Prover Network cluster.
pub const SP1_PROVER_HOSTED: &str = "hosted";

/// `SP1_PROVER` value selecting local CPU proving/wrapping.
pub const SP1_PROVER_CPU: &str = "cpu";

/// `SP1_PROVER` value selecting SP1's mock prover for dry-run verification.
pub const SP1_PROVER_MOCK: &str = "mock";

/// Primary environment variable holding the Succinct Network signer private key (`sp1-sdk` v6).
pub const ENV_NETWORK_PRIVATE_KEY: &str = "NETWORK_PRIVATE_KEY";

/// Fallback environment variable from `.env.example` holding the Succinct Network private key.
pub const ENV_SP1_PRIVATE_KEY: &str = "SP1_PRIVATE_KEY";

/// Canonical proving-system identifier for BN254 Groth16 fixtures.
pub const PROVING_SYSTEM_GROTH16: &str = "groth16";

/// Canonical proving-system identifier for BN254 PLONK fixtures.
pub const PROVING_SYSTEM_PLONK: &str = "plonk";

/// File extension for serialized Foundry `EvmProofFixture` JSON artifacts.
pub const PROOF_FIXTURE_EXTENSION: &str = "json";

/// Conversion factor from seconds to milliseconds for wall-clock timing metrics.
pub const MILLISECONDS_PER_SECOND: f64 = 1_000.0;

/// Zero placeholder for timing metrics not measured in Stage A (`ExecOnly`).
pub const UNMEASURED_TIME_MS: f64 = 0.0;

/// Zero placeholder for peak RSS when not externally populated by `/usr/bin/time -l`.
pub const UNMEASURED_PEAK_RSS_MB: f64 = 0.0;

/// Zero placeholder for proof byte lengths not produced in Stage A (`ExecOnly`).
pub const NO_PROOF_BYTES: usize = 0;
