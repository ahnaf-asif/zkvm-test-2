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

/// Guest exit code indicating normal termination in `ExecutionReport::exit_code`.
pub const GUEST_EXIT_SUCCESS: u64 = 0;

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

/// Conversion factor from seconds to milliseconds for wall-clock timing metrics.
pub const MILLISECONDS_PER_SECOND: f64 = 1_000.0;

/// Zero placeholder for timing metrics not measured in Stage A (`ExecOnly`).
pub const UNMEASURED_TIME_MS: f64 = 0.0;

/// Zero placeholder for peak RSS when not externally populated by `/usr/bin/time -l`.
pub const UNMEASURED_PEAK_RSS_MB: f64 = 0.0;

/// Zero placeholder for proof byte lengths not produced in Stage A (`ExecOnly`).
pub const NO_PROOF_BYTES: usize = 0;
