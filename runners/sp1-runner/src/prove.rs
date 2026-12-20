//! Stage B (`ProvingMode::CoreProve`) local STARK proving and verification for SP1.
//!
//! Runs a lightweight execution pass to extract cycle-tracker metrics, sets up the
//! SP1 proving/verifying keys, generates a Core FRI-STARK proof on CPU, verifies it
//! cryptographically, and records `prove_ms`, `verify_ms`, `core_proof_bytes`, and
//! the actual proven shard count into [`RunMetrics`].

use std::time::Instant;

use bench_common::{ProvingMode, RunMetrics, RunnerCliArgs};
use sp1_sdk::{
    Elf, ProveRequest, Prover, ProverClient, ProvingKey, SP1Proof, SP1ProofWithPublicValues,
    SP1Stdin,
};
use workloads_core::WorkloadPayload;

use crate::constants::{
    MILLISECONDS_PER_SECOND, NO_PROOF_BYTES, STATUS_OK, UNMEASURED_PEAK_RSS_MB, UNMEASURED_TIME_MS,
    VM_NAME,
};
use crate::exec::{execute_guest, ExecOutcome};

/// Raw metrics extracted from a single SP1 Stage B (`CoreProve`) run.
#[derive(Clone, Debug, PartialEq)]
pub struct CoreProveOutcome {
    /// Execution metrics and committed public journal from the pre-prove trace.
    pub exec: ExecOutcome,
    /// `N_shards`: Actual number of proven Core STARK shards.
    pub shards: u32,
    /// `T_core` (ms): Wall-clock time to generate the Core STARK proof.
    pub prove_ms: f64,
    /// Off-chain verification time (ms).
    pub verify_ms: f64,
    /// `pi_core` (Bytes): Serialized byte length of the Core STARK proof bundle.
    pub core_proof_bytes: usize,
}

/// Extracts the proven shard count from an [`SP1Proof::Core`] bundle, falling back to
/// `fallback_shards` if the proof variant is not `Core` or has zero shards.
///
/// # Errors
///
/// Returns an error if the Core shard count exceeds `u32::MAX`.
pub fn extract_core_shard_count(proof: &SP1Proof, fallback_shards: u32) -> Result<u32, String> {
    match proof {
        SP1Proof::Core(shard_proofs) if !shard_proofs.is_empty() => {
            u32::try_from(shard_proofs.len()).map_err(|_| {
                format!(
                    "SP1 Core shard count {} exceeds u32::MAX",
                    shard_proofs.len()
                )
            })
        }
        _ => Ok(fallback_shards),
    }
}

/// Computes the exact `bincode` serialized byte length of `proof` without allocating
/// a multi-megabyte buffer (matching [`SP1ProofWithPublicValues::save`]).
///
/// # Errors
///
/// Returns an error if `bincode` size calculation fails or overflows `usize`.
pub fn serialized_proof_size_bytes(proof: &SP1ProofWithPublicValues) -> Result<usize, String> {
    let size_u64 = bincode::serialized_size(proof)
        .map_err(|err| format!("Failed to measure serialized SP1 Core proof size: {err}"))?;
    usize::try_from(size_u64)
        .map_err(|_| format!("Serialized SP1 Core proof size {size_u64} exceeds usize::MAX"))
}

/// Builds a standardized [`RunMetrics`] row for a Stage B (`CoreProve`) run.
#[must_use]
pub fn build_core_metrics(args: &RunnerCliArgs, outcome: &CoreProveOutcome) -> RunMetrics {
    RunMetrics {
        vm: VM_NAME.to_string(),
        workload: args.workload.as_str().to_string(),
        batch_n: args.batch_n,
        param_value: args.param_value,
        policy: args.policy,
        hash_alg: args.hash_alg,
        precompiles_enabled: args.precompiles_enabled,
        mode: ProvingMode::CoreProve,
        cycles_user: outcome.exec.cycles_user,
        cycles_predicate: outcome.exec.cycles_predicate,
        cycles_padded: outcome.exec.cycles_padded,
        shards: outcome.shards,
        exec_ms: outcome.exec.exec_ms,
        prove_ms: outcome.prove_ms,
        wrap_ms: UNMEASURED_TIME_MS,
        verify_ms: outcome.verify_ms,
        core_proof_bytes: outcome.core_proof_bytes,
        evm_proof_bytes: NO_PROOF_BYTES,
        journal_bytes: outcome.exec.public_values.len(),
        peak_rss_mb: UNMEASURED_PEAK_RSS_MB,
        status: STATUS_OK.to_string(),
    }
}

/// Generates and verifies an SP1 Core FRI-STARK proof locally on CPU for `payload`.
///
/// # Errors
///
/// Returns an error if guest execution, key setup, proving, journal parity validation,
/// cryptographic verification, or proof-size serialization fails.
pub async fn run_core_prove(
    args: &RunnerCliArgs,
    elf: Elf,
    payload: &WorkloadPayload,
) -> Result<RunMetrics, String> {
    let client = ProverClient::builder().cpu().build().await;

    let exec_outcome = execute_guest(&client, elf.clone(), payload).await?;

    let pk = client
        .setup(elf)
        .await
        .map_err(|err| format!("SP1 CoreProve setup failed: {err}"))?;

    let mut stdin = SP1Stdin::new();
    stdin.write(payload);

    let prove_started = Instant::now();
    let proof = client
        .prove(&pk, stdin)
        .core()
        .await
        .map_err(|err| format!("SP1 CoreProve proving failed: {err}"))?;
    let prove_ms = prove_started.elapsed().as_secs_f64() * MILLISECONDS_PER_SECOND;

    let proven_journal = proof.public_values.as_slice();
    if proven_journal != exec_outcome.public_values.as_slice() {
        return Err(format!(
            "SP1 CoreProve public journal mismatch: proof committed {} bytes, execution committed {} bytes",
            proven_journal.len(),
            exec_outcome.public_values.len()
        ));
    }

    let verify_started = Instant::now();
    client
        .verify(&proof, pk.verifying_key(), None)
        .map_err(|err| format!("SP1 CoreProve verification failed: {err}"))?;
    let verify_ms = verify_started.elapsed().as_secs_f64() * MILLISECONDS_PER_SECOND;

    let shards = extract_core_shard_count(&proof.proof, exec_outcome.shards)?;
    let core_proof_bytes = serialized_proof_size_bytes(&proof)?;

    let outcome = CoreProveOutcome {
        exec: exec_outcome,
        shards,
        prove_ms,
        verify_ms,
        core_proof_bytes,
    };

    Ok(build_core_metrics(args, &outcome))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_core_proof_uses_fallback_shard_count() {
        let fallback_shards = 3_u32;
        let empty_core = SP1Proof::Core(Vec::new());
        assert_eq!(
            extract_core_shard_count(&empty_core, fallback_shards).unwrap(),
            fallback_shards
        );
    }

    #[test]
    fn build_core_metrics_populates_stage_b_fields() {
        let args = RunnerCliArgs::parse_from_iter([
            "--workload",
            "w2",
            "--batch-n",
            "4",
            "--bits",
            "32",
            "--mode",
            "core",
            "--precompiles",
            "true",
        ])
        .expect("CLI args should parse");

        let expected_journal_bytes = 36_usize;
        let expected_cycles_user = 12_000_u64;
        let expected_cycles_predicate = 9_500_u64;
        let expected_cycles_padded = 16_384_u64;
        let expected_shards = 2_u32;
        let expected_exec_ms = 14.5_f64;
        let expected_prove_ms = 2_450.25_f64;
        let expected_verify_ms = 18.75_f64;
        let expected_core_bytes = 512_000_usize;

        let outcome = CoreProveOutcome {
            exec: ExecOutcome {
                public_values: vec![0_u8; expected_journal_bytes],
                cycles_user: expected_cycles_user,
                cycles_predicate: expected_cycles_predicate,
                cycles_padded: expected_cycles_padded,
                shards: 1,
                exec_ms: expected_exec_ms,
            },
            shards: expected_shards,
            prove_ms: expected_prove_ms,
            verify_ms: expected_verify_ms,
            core_proof_bytes: expected_core_bytes,
        };

        let metrics = build_core_metrics(&args, &outcome);
        assert_eq!(metrics.vm, VM_NAME);
        assert_eq!(metrics.mode, ProvingMode::CoreProve);
        assert_eq!(metrics.shards, expected_shards);
        assert_eq!(metrics.core_proof_bytes, expected_core_bytes);
        assert_eq!(metrics.evm_proof_bytes, NO_PROOF_BYTES);
        assert_eq!(metrics.journal_bytes, expected_journal_bytes);
        assert_eq!(metrics.status, STATUS_OK);
        assert!((metrics.prove_ms - expected_prove_ms).abs() < f64::EPSILON);
        assert!((metrics.verify_ms - expected_verify_ms).abs() < f64::EPSILON);
        assert!((metrics.wrap_ms - UNMEASURED_TIME_MS).abs() < f64::EPSILON);
    }
}
