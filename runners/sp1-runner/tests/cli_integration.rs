//! End-to-end CLI integration tests for `sp1-runner`.
//!
//! Validates CLI parsing, `--precompiles` ELF selection, Stage C backend validation,
//! clean `stderr`/`stdout` separation, and schema-valid `RunMetrics` JSON/CSV emission.

use std::fs;
use std::path::PathBuf;
use std::process::Command;

use bench_common::{ProvingMode, RunMetrics};

const RUNNER_BIN: &str = env!("CARGO_BIN_EXE_sp1-runner");
const ENV_ELF_UNPATCHED: &str = "SP1_ELF_UNPATCHED";
const ENV_ELF_PRECOMPILED: &str = "SP1_ELF_PRECOMPILED";
const ENV_SP1_PROVER: &str = "SP1_PROVER";
const ENV_NETWORK_PRIVATE_KEY: &str = "NETWORK_PRIVATE_KEY";
const ENV_SP1_PRIVATE_KEY: &str = "SP1_PRIVATE_KEY";
const EXPECTED_VM: &str = "sp1";
const EXPECTED_STATUS_ERROR: &str = "ERROR";
const EXPECTED_CSV_LINE_COUNT: usize = 2;
const EXPECTED_ZERO_CYCLES: u64 = 0;
const DUMMY_ELF_BYTES: &[u8] = b"\x7fELFdummy";

fn test_temp_dir(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("sp1_runner_it_{name}"));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("test temp dir should be created");
    dir
}

#[test]
fn missing_elf_records_structured_failure_metrics_and_keeps_stdout_clean() {
    let dir = test_temp_dir("missing_elf");
    let json_out = dir.join("metrics.json");
    let csv_out = dir.join("metrics.csv");
    let missing_elf = dir.join("does_not_exist.elf");

    let output = Command::new(RUNNER_BIN)
        .env(ENV_ELF_PRECOMPILED, &missing_elf)
        .args([
            "--workload",
            "w4a",
            "--batch-n",
            "4",
            "--mode",
            "exec",
            "--precompiles",
            "true",
            "--output-json",
            json_out.to_str().expect("valid UTF-8 path"),
            "--output-csv",
            csv_out.to_str().expect("valid UTF-8 path"),
        ])
        .output()
        .expect("sp1-runner should spawn");

    assert!(!output.status.success());
    assert!(
        output.stdout.is_empty(),
        "stdout must stay empty on error to avoid polluting pipe consumers"
    );

    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains(ENV_ELF_PRECOMPILED), "stderr: {stderr}");

    let metrics: RunMetrics = serde_json::from_str(
        &fs::read_to_string(&json_out).expect("failure JSON metrics should be written"),
    )
    .expect("failure JSON should parse as RunMetrics");
    assert_eq!(metrics.vm, EXPECTED_VM);
    assert_eq!(metrics.workload, "W4");
    assert_eq!(metrics.batch_n, 4);
    assert!(metrics.precompiles_enabled);
    assert_eq!(metrics.mode, ProvingMode::ExecOnly);
    assert_eq!(metrics.cycles_user, EXPECTED_ZERO_CYCLES);
    assert_eq!(metrics.status, EXPECTED_STATUS_ERROR);

    let csv_text = fs::read_to_string(&csv_out).expect("failure CSV metrics should be written");
    let lines: Vec<&str> = csv_text.lines().collect();
    assert_eq!(lines.len(), EXPECTED_CSV_LINE_COUNT);
    assert_eq!(lines[0], RunMetrics::CSV_HEADER);
    assert!(lines[1].ends_with(EXPECTED_STATUS_ERROR));

    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn empty_elf_file_returns_clear_error() {
    let dir = test_temp_dir("empty_elf");
    let empty_elf = dir.join("empty.elf");
    fs::write(&empty_elf, []).expect("empty file should be created");

    let output = Command::new(RUNNER_BIN)
        .env(ENV_ELF_UNPATCHED, &empty_elf)
        .args(["--workload", "w1", "--batch-n", "2", "--mode", "exec"])
        .output()
        .expect("sp1-runner should spawn");

    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("is empty"), "stderr: {stderr}");

    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn stage_c_rejects_unsupported_sp1_prover_backend() {
    let dir = test_temp_dir("invalid_prover_backend");
    let dummy_elf = dir.join("dummy.elf");
    fs::write(&dummy_elf, DUMMY_ELF_BYTES).expect("dummy ELF should be created");

    let output = Command::new(RUNNER_BIN)
        .env(ENV_ELF_UNPATCHED, &dummy_elf)
        .env(ENV_SP1_PROVER, "invalid-backend")
        .args(["--workload", "w2", "--batch-n", "1", "--mode", "groth16"])
        .output()
        .expect("sp1-runner should spawn");

    assert!(!output.status.success());
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains(ENV_SP1_PROVER), "stderr: {stderr}");
    assert!(stderr.contains("invalid-backend"), "stderr: {stderr}");

    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn stage_c_network_backend_requires_private_key() {
    let dir = test_temp_dir("missing_network_key");
    let dummy_elf = dir.join("dummy.elf");
    fs::write(&dummy_elf, DUMMY_ELF_BYTES).expect("dummy ELF should be created");

    let output = Command::new(RUNNER_BIN)
        .env(ENV_ELF_UNPATCHED, &dummy_elf)
        .env(ENV_SP1_PROVER, "network")
        .env_remove(ENV_NETWORK_PRIVATE_KEY)
        .env_remove(ENV_SP1_PRIVATE_KEY)
        .args(["--workload", "w2", "--batch-n", "1", "--mode", "plonk"])
        .output()
        .expect("sp1-runner should spawn");

    assert!(!output.status.success());
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains(ENV_NETWORK_PRIVATE_KEY), "stderr: {stderr}");
    assert!(stderr.contains(ENV_SP1_PRIVATE_KEY), "stderr: {stderr}");

    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn invalid_cli_flag_fails_gracefully_without_panicking() {
    let output = Command::new(RUNNER_BIN)
        .arg("--unknown-flag")
        .output()
        .expect("sp1-runner should spawn");

    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(
        stderr.contains("Unrecognized CLI argument"),
        "stderr: {stderr}"
    );
}
