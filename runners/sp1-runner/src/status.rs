//! Standardized [`RunMetrics`] emission and failure status classification.
//!
//! Ensures every invocation of `sp1-runner` writes clean, schema-valid JSON/CSV
//! rows (including structured failure rows when `--output-json` or `--output-csv`
//! is configured) without polluting `stdout` on errors.

use bench_common::{RunMetrics, RunnerCliArgs};

use crate::constants::{
    NO_PROOF_BYTES, STATUS_ERROR, STATUS_OOM, STATUS_TIMEOUT, UNMEASURED_PEAK_RSS_MB,
    UNMEASURED_TIME_MS, VM_NAME, ZERO_CYCLES, ZERO_JOURNAL_BYTES, ZERO_SHARDS,
};

/// Classifies an error message into a canonical `RunMetrics::status` token.
#[must_use]
pub fn classify_error_status(error_message: &str) -> &'static str {
    let lower = error_message.to_ascii_lowercase();
    if lower.contains("out of memory")
        || lower.contains("cannot allocate memory")
        || lower.contains("oom")
    {
        STATUS_OOM
    } else if lower.contains("timed out") || lower.contains("timeout") {
        STATUS_TIMEOUT
    } else {
        STATUS_ERROR
    }
}

/// Builds a schema-valid [`RunMetrics`] row recording a failed run.
#[must_use]
pub fn build_failure_metrics(args: &RunnerCliArgs, status: &str) -> RunMetrics {
    RunMetrics {
        vm: VM_NAME.to_string(),
        workload: args.workload.as_str().to_string(),
        batch_n: args.batch_n,
        param_value: args.param_value,
        policy: args.policy,
        hash_alg: args.hash_alg,
        precompiles_enabled: args.precompiles_enabled,
        mode: args.mode,
        cycles_user: ZERO_CYCLES,
        cycles_predicate: ZERO_CYCLES,
        cycles_padded: ZERO_CYCLES,
        shards: ZERO_SHARDS,
        exec_ms: UNMEASURED_TIME_MS,
        prove_ms: UNMEASURED_TIME_MS,
        wrap_ms: UNMEASURED_TIME_MS,
        verify_ms: UNMEASURED_TIME_MS,
        core_proof_bytes: NO_PROOF_BYTES,
        evm_proof_bytes: NO_PROOF_BYTES,
        journal_bytes: ZERO_JOURNAL_BYTES,
        peak_rss_mb: UNMEASURED_PEAK_RSS_MB,
        status: status.to_string(),
    }
}

/// Persists `metrics` to `--output-json` and/or `--output-csv` if configured,
/// and optionally prints pretty JSON to `stdout`.
///
/// # Errors
///
/// Returns an error if file I/O or JSON serialization fails.
pub fn emit_metrics(
    args: &RunnerCliArgs,
    metrics: &RunMetrics,
    print_stdout: bool,
) -> Result<(), String> {
    if let Some(ref json_path) = args.output_json {
        metrics.write_json(json_path)?;
    }
    if let Some(ref csv_path) = args.output_csv {
        metrics.append_csv(csv_path)?;
    }

    if print_stdout {
        let rendered = serde_json::to_string_pretty(metrics)
            .map_err(|err| format!("Failed to format RunMetrics JSON for stdout: {err}"))?;
        println!("{rendered}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::*;

    #[test]
    fn classifies_oom_timeout_and_generic_errors() {
        assert_eq!(
            classify_error_status("process killed: Out of Memory"),
            STATUS_OOM
        );
        assert_eq!(classify_error_status("OOM ceiling reached"), STATUS_OOM);
        assert_eq!(
            classify_error_status("prover request timed out"),
            STATUS_TIMEOUT
        );
        assert_eq!(
            classify_error_status("Failed to read SP1 ELF"),
            STATUS_ERROR
        );
    }

    #[test]
    fn failure_metrics_serialize_cleanly_to_json_and_csv() {
        let temp_dir = std::env::temp_dir().join("sp1_runner_status_unit_test");
        let _ = fs::remove_dir_all(&temp_dir);
        let json_path = temp_dir.join("failed.json");
        let csv_path = temp_dir.join("failed.csv");

        let args = RunnerCliArgs::parse_from_iter([
            "--workload",
            "w1",
            "--batch-n",
            "8",
            "--mode",
            "exec",
            "--output-json",
            json_path.to_str().expect("valid UTF-8 path"),
            "--output-csv",
            csv_path.to_str().expect("valid UTF-8 path"),
        ])
        .expect("CLI args should parse");

        let metrics = build_failure_metrics(&args, STATUS_ERROR);
        emit_metrics(&args, &metrics, false).expect("failure metrics should write cleanly");

        let parsed: RunMetrics =
            serde_json::from_str(&fs::read_to_string(&json_path).expect("JSON file should exist"))
                .expect("JSON should deserialize to RunMetrics");
        assert_eq!(parsed, metrics);
        assert_eq!(parsed.status, STATUS_ERROR);
        assert_eq!(parsed.cycles_user, ZERO_CYCLES);

        let csv_contents = fs::read_to_string(&csv_path).expect("CSV file should exist");
        let lines: Vec<&str> = csv_contents.lines().collect();
        assert_eq!(lines.len(), 2);
        assert_eq!(lines[0], RunMetrics::CSV_HEADER);
        assert!(lines[1].ends_with(STATUS_ERROR));

        let _ = fs::remove_dir_all(&temp_dir);
    }
}
