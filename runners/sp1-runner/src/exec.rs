//! Stage A (`ProvingMode::ExecOnly`) execution profiling for SP1.
//!
//! Runs the selected SP1 guest ELF via `ProverClient::builder().light().build()`,
//! extracts unpadded cycles (`C_user`), pure predicate cycles (`C_predicate`),
//! shard-padded trace cycles (`C_padded`), shard count (`N_shards`), and wall-clock
//! execution time (`T_exec`), and verifies journal parity against `workloads-core`.

use std::time::Instant;

use bench_common::{ProvingMode, RunMetrics, RunnerCliArgs};
use sp1_core_executor::SP1CoreOpts;
use sp1_sdk::{Elf, ExecutionReport, Prover, ProverClient, SP1Stdin};
use workloads_core::{execute_workload, WorkloadPayload};

use crate::constants::{
    CYCLE_TRACKER_PREDICATE_LABEL, GUEST_EXIT_SUCCESS, MILLISECONDS_PER_SECOND, NO_PROOF_BYTES,
    PARTIAL_SHARD_INCREMENT, STATUS_OK, UNMEASURED_PEAK_RSS_MB, UNMEASURED_TIME_MS, VM_NAME,
    ZERO_CYCLES, ZERO_SHARDS,
};

/// Raw metrics extracted from a single SP1 `ExecOnly` run.
#[derive(Clone, Debug, PartialEq)]
pub struct ExecOutcome {
    /// Serialized public journal bytes committed by the SP1 guest.
    pub public_values: Vec<u8>,
    /// `C_user`: Total unpadded RISC-V instructions executed by the guest.
    pub cycles_user: u64,
    /// `C_predicate`: Cycles spent inside `execute_workload` via cycle tracker.
    pub cycles_predicate: u64,
    /// `C_padded`: Total power-of-two padded trace height across all shards.
    pub cycles_padded: u64,
    /// `N_shards`: Number of trace segments/shards required for execution.
    pub shards: u32,
    /// `T_exec` (ms): Native execution-only wall-clock runtime.
    pub exec_ms: f64,
}

/// Computes `(shards, cycles_padded)` from `cycles_user` using SP1's configured
/// per-shard height threshold (`SP1CoreOpts::sharding_threshold.height_threshold`).
///
/// Each full shard contributes `shard_height_limit` padded cycles; any trailing
/// partial shard is padded up to its next power of two (capped at `shard_height_limit`).
///
/// # Errors
///
/// Returns an error if `shard_height_limit` is zero or the computed shard count
/// overflows `u32`.
pub fn compute_shard_metrics(
    cycles_user: u64,
    shard_height_limit: u64,
) -> Result<(u32, u64), String> {
    if shard_height_limit == ZERO_CYCLES {
        return Err("SP1 shard height threshold must be non-zero".to_string());
    }
    if cycles_user == ZERO_CYCLES {
        return Ok((ZERO_SHARDS, ZERO_CYCLES));
    }

    let full_shards = cycles_user / shard_height_limit;
    let remainder = cycles_user % shard_height_limit;

    let (total_shards, trailing_padded) = if remainder == ZERO_CYCLES {
        (full_shards, ZERO_CYCLES)
    } else {
        let padded_remainder = remainder
            .checked_next_power_of_two()
            .unwrap_or(shard_height_limit)
            .min(shard_height_limit);
        (
            full_shards
                .checked_add(PARTIAL_SHARD_INCREMENT)
                .ok_or_else(|| "SP1 shard count overflowed u64".to_string())?,
            padded_remainder,
        )
    };

    let shards_u32 = u32::try_from(total_shards)
        .map_err(|_| format!("SP1 shard count {total_shards} exceeds u32::MAX"))?;
    let full_padded = full_shards
        .checked_mul(shard_height_limit)
        .ok_or_else(|| "SP1 padded cycle count overflowed u64".to_string())?;
    let cycles_padded = full_padded
        .checked_add(trailing_padded)
        .ok_or_else(|| "SP1 total padded cycle count overflowed u64".to_string())?;

    Ok((shards_u32, cycles_padded))
}

/// Extracts `C_predicate` from `ExecutionReport::cycle_tracker` using the canonical
/// `"predicate"` tracker label emitted by both SP1 guests.
///
/// # Errors
///
/// Returns an error if the `"predicate"` cycle-tracker entry is missing from `report`.
pub fn extract_predicate_cycles(report: &ExecutionReport) -> Result<u64, String> {
    report
        .cycle_tracker
        .get(CYCLE_TRACKER_PREDICATE_LABEL)
        .copied()
        .ok_or_else(|| {
            format!(
                "SP1 ExecutionReport is missing cycle_tracker entry '{CYCLE_TRACKER_PREDICATE_LABEL}'"
            )
        })
}

/// Builds a standardized [`RunMetrics`] row for a Stage A (`ExecOnly`) execution.
#[must_use]
pub fn build_exec_metrics(args: &RunnerCliArgs, outcome: &ExecOutcome) -> RunMetrics {
    RunMetrics {
        vm: VM_NAME.to_string(),
        workload: args.workload.as_str().to_string(),
        batch_n: args.batch_n,
        param_value: args.param_value,
        policy: args.policy,
        hash_alg: args.hash_alg,
        precompiles_enabled: args.precompiles_enabled,
        mode: ProvingMode::ExecOnly,
        cycles_user: outcome.cycles_user,
        cycles_predicate: outcome.cycles_predicate,
        cycles_padded: outcome.cycles_padded,
        shards: outcome.shards,
        exec_ms: outcome.exec_ms,
        prove_ms: UNMEASURED_TIME_MS,
        wrap_ms: UNMEASURED_TIME_MS,
        verify_ms: UNMEASURED_TIME_MS,
        core_proof_bytes: NO_PROOF_BYTES,
        evm_proof_bytes: NO_PROOF_BYTES,
        journal_bytes: outcome.public_values.len(),
        peak_rss_mb: UNMEASURED_PEAK_RSS_MB,
        status: STATUS_OK.to_string(),
    }
}

/// Executes `payload` on any SP1 [`Prover`] implementation and returns the raw [`ExecOutcome`],
/// verifying guest exit status and exact journal parity against `workloads-core`.
///
/// # Errors
///
/// Returns an error if SP1 execution fails, exits with a non-zero code, misses the predicate
/// cycle-tracker report, or commits a journal differing from `workloads-core`.
pub async fn execute_guest<P: Prover>(
    client: &P,
    elf: Elf,
    payload: &WorkloadPayload,
) -> Result<ExecOutcome, String> {
    let mut stdin = SP1Stdin::new();
    stdin.write(payload);

    let started = Instant::now();
    let (public_values, report) = client
        .execute(elf, stdin)
        .await
        .map_err(|err| format!("SP1 guest execution failed: {err}"))?;
    let exec_ms = started.elapsed().as_secs_f64() * MILLISECONDS_PER_SECOND;

    if report.exit_code != GUEST_EXIT_SUCCESS {
        return Err(format!(
            "SP1 guest exited with non-zero status code {}",
            report.exit_code
        ));
    }

    let committed_bytes = public_values.as_slice().to_vec();
    let expected_journal = execute_workload(payload);
    if committed_bytes != expected_journal {
        return Err(format!(
            "SP1 guest journal mismatch: got {} bytes, expected {} bytes from workloads-core",
            committed_bytes.len(),
            expected_journal.len()
        ));
    }

    let cycles_user = report.total_instruction_count();
    let cycles_predicate = extract_predicate_cycles(&report)?;
    let shard_height_limit = SP1CoreOpts::default().sharding_threshold.height_threshold;
    let (shards, cycles_padded) = compute_shard_metrics(cycles_user, shard_height_limit)?;

    Ok(ExecOutcome {
        public_values: committed_bytes,
        cycles_user,
        cycles_predicate,
        cycles_padded,
        shards,
        exec_ms,
    })
}

/// Executes `payload` inside SP1 in Stage A (`ExecOnly`) mode without generating a proof.
///
/// # Errors
///
/// Returns an error if SP1 guest execution fails, exits with a non-zero code, misses
/// the predicate cycle-tracker report, or commits a journal differing from `workloads-core`.
pub async fn run_exec_only(
    args: &RunnerCliArgs,
    elf: Elf,
    payload: &WorkloadPayload,
) -> Result<RunMetrics, String> {
    let client = ProverClient::builder().light().build().await;
    let outcome = execute_guest(&client, elf, payload).await?;
    Ok(build_exec_metrics(args, &outcome))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shard_metrics_handle_zero_single_and_multi_shard_cases() {
        let shard_limit = SP1CoreOpts::default().sharding_threshold.height_threshold;

        assert_eq!(compute_shard_metrics(0, shard_limit).unwrap(), (0, 0));

        let small_cycles = 1_000_u64;
        let expected_small_padded = small_cycles.next_power_of_two();
        assert_eq!(
            compute_shard_metrics(small_cycles, shard_limit).unwrap(),
            (1, expected_small_padded)
        );

        assert_eq!(
            compute_shard_metrics(shard_limit, shard_limit).unwrap(),
            (1, shard_limit)
        );

        let extra_cycles = 500_u64;
        let expected_multi_padded = shard_limit + extra_cycles.next_power_of_two();
        assert_eq!(
            compute_shard_metrics(shard_limit + extra_cycles, shard_limit).unwrap(),
            (2, expected_multi_padded)
        );
    }

    #[test]
    fn extract_predicate_cycles_reads_canonical_label() {
        let mut report = ExecutionReport::default();
        assert!(extract_predicate_cycles(&report).is_err());

        let tracked_cycles = 42_500_u64;
        report
            .cycle_tracker
            .insert(CYCLE_TRACKER_PREDICATE_LABEL.to_string(), tracked_cycles);
        assert_eq!(extract_predicate_cycles(&report).unwrap(), tracked_cycles);
    }
}
