//! Stage C (`SnarkWrapGroth16` & `SnarkWrapPlonk`) SNARK wrapping and
//! Foundry `EvmProofFixture` export for SP1.
//!
//! Supports Succinct Prover Network (`SP1_PROVER=network` / `hosted`), local CPU
//! wrapping (`SP1_PROVER=cpu` or unset), and dry-run mock mode (`SP1_PROVER=mock`).

use std::env;
use std::time::Instant;

use bench_common::{ProvingMode, RunMetrics, RunnerCliArgs};
use sp1_sdk::{Elf, HashableKey, ProveRequest, Prover, ProverClient, ProvingKey, SP1Stdin};
use workloads_core::WorkloadPayload;

use crate::constants::{
    ENV_NETWORK_PRIVATE_KEY, ENV_SP1_PRIVATE_KEY, ENV_SP1_PROVER, MILLISECONDS_PER_SECOND,
    NO_PROOF_BYTES, PROVING_SYSTEM_GROTH16, PROVING_SYSTEM_PLONK, SP1_PROVER_CPU,
    SP1_PROVER_HOSTED, SP1_PROVER_MOCK, SP1_PROVER_NETWORK, STATUS_OK, UNMEASURED_PEAK_RSS_MB,
    UNMEASURED_TIME_MS, VM_NAME,
};
use crate::exec::{execute_guest, ExecOutcome};
use crate::fixture::{build_evm_fixture, resolve_proof_fixture_path};

/// Target on-chain BN254 SNARK wrapper system for Stage C.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SnarkSystem {
    /// BN254 Groth16 wrapper (lowest on-chain verification gas).
    Groth16,
    /// BN254 PLONK wrapper (universal setup).
    Plonk,
}

impl SnarkSystem {
    /// Converts a Stage C [`ProvingMode`] into a [`SnarkSystem`].
    ///
    /// # Errors
    ///
    /// Returns an error if `mode` is not `SnarkWrapGroth16` or `SnarkWrapPlonk`.
    pub fn from_proving_mode(mode: ProvingMode) -> Result<Self, String> {
        match mode {
            ProvingMode::SnarkWrapGroth16 => Ok(Self::Groth16),
            ProvingMode::SnarkWrapPlonk => Ok(Self::Plonk),
            other => Err(format!(
                "Expected SnarkWrapGroth16 or SnarkWrapPlonk, got {other:?}"
            )),
        }
    }

    /// Returns the corresponding [`ProvingMode`].
    #[must_use]
    pub const fn proving_mode(self) -> ProvingMode {
        match self {
            Self::Groth16 => ProvingMode::SnarkWrapGroth16,
            Self::Plonk => ProvingMode::SnarkWrapPlonk,
        }
    }

    /// Returns the canonical proving-system slug (`"groth16"` or `"plonk"`).
    #[must_use]
    pub const fn slug(self) -> &'static str {
        match self {
            Self::Groth16 => PROVING_SYSTEM_GROTH16,
            Self::Plonk => PROVING_SYSTEM_PLONK,
        }
    }
}

/// Raw metrics and on-chain artifacts extracted from a Stage C SNARK wrap run.
#[derive(Clone, Debug, PartialEq)]
pub struct SnarkWrapOutcome {
    /// Execution metrics and committed public journal from the pre-wrap trace.
    pub exec: ExecOutcome,
    /// Target SNARK wrapping system (`Groth16` or `Plonk`).
    pub system: SnarkSystem,
    /// `T_wrap` (ms): Wall-clock time to generate the wrapped BN254 SNARK proof.
    pub wrap_ms: f64,
    /// Off-chain verification time (ms).
    pub verify_ms: f64,
    /// 32-byte BN254 program verification key hash (`vk.bytes32_raw()`).
    pub vkey_bytes: [u8; 32],
    /// On-chain Solidity verifier proof bytes (`proof.bytes()`).
    pub evm_proof_bytes: Vec<u8>,
}

/// Builds a standardized [`RunMetrics`] row for a Stage C SNARK wrapping run.
#[must_use]
pub fn build_wrap_metrics(args: &RunnerCliArgs, outcome: &SnarkWrapOutcome) -> RunMetrics {
    RunMetrics {
        vm: VM_NAME.to_string(),
        workload: args.workload.as_str().to_string(),
        batch_n: args.batch_n,
        param_value: args.param_value,
        policy: args.policy,
        hash_alg: args.hash_alg,
        precompiles_enabled: args.precompiles_enabled,
        mode: outcome.system.proving_mode(),
        cycles_user: outcome.exec.cycles_user,
        cycles_predicate: outcome.exec.cycles_predicate,
        cycles_padded: outcome.exec.cycles_padded,
        shards: outcome.exec.shards,
        exec_ms: outcome.exec.exec_ms,
        prove_ms: UNMEASURED_TIME_MS,
        wrap_ms: outcome.wrap_ms,
        verify_ms: outcome.verify_ms,
        core_proof_bytes: NO_PROOF_BYTES,
        evm_proof_bytes: outcome.evm_proof_bytes.len(),
        journal_bytes: outcome.exec.public_values.len(),
        peak_rss_mb: UNMEASURED_PEAK_RSS_MB,
        status: STATUS_OK.to_string(),
    }
}

fn read_network_private_key() -> Result<String, String> {
    if let Ok(key) = env::var(ENV_NETWORK_PRIVATE_KEY) {
        if !key.trim().is_empty() {
            return Ok(key);
        }
    }
    if let Ok(key) = env::var(ENV_SP1_PRIVATE_KEY) {
        if !key.trim().is_empty() {
            return Ok(key);
        }
    }
    Err(format!(
        "SP1 network prover requires `{ENV_NETWORK_PRIVATE_KEY}` or `{ENV_SP1_PRIVATE_KEY}` to be set"
    ))
}

async fn prove_and_verify_snark<P: Prover>(
    client: &P,
    elf: Elf,
    payload: &WorkloadPayload,
    system: SnarkSystem,
) -> Result<SnarkWrapOutcome, String> {
    let exec_outcome = execute_guest(client, elf.clone(), payload).await?;

    let pk = client
        .setup(elf)
        .await
        .map_err(|err| format!("SP1 Stage C setup failed: {err}"))?;

    let mut stdin = SP1Stdin::new();
    stdin.write(payload);

    let wrap_started = Instant::now();
    let proof = match system {
        SnarkSystem::Groth16 => client
            .prove(&pk, stdin)
            .groth16()
            .await
            .map_err(|err| format!("SP1 Groth16 wrapping failed: {err}"))?,
        SnarkSystem::Plonk => client
            .prove(&pk, stdin)
            .plonk()
            .await
            .map_err(|err| format!("SP1 PLONK wrapping failed: {err}"))?,
    };
    let wrap_ms = wrap_started.elapsed().as_secs_f64() * MILLISECONDS_PER_SECOND;

    let proven_journal = proof.public_values.as_slice();
    if proven_journal != exec_outcome.public_values.as_slice() {
        return Err(format!(
            "SP1 Stage C public journal mismatch: proof committed {} bytes, execution committed {} bytes",
            proven_journal.len(),
            exec_outcome.public_values.len()
        ));
    }

    let verify_started = Instant::now();
    client
        .verify(&proof, pk.verifying_key(), None)
        .map_err(|err| format!("SP1 Stage C verification failed: {err}"))?;
    let verify_ms = verify_started.elapsed().as_secs_f64() * MILLISECONDS_PER_SECOND;

    let vkey_bytes = pk.verifying_key().bytes32_raw();
    let evm_proof_bytes = proof.bytes();

    Ok(SnarkWrapOutcome {
        exec: exec_outcome,
        system,
        wrap_ms,
        verify_ms,
        vkey_bytes,
        evm_proof_bytes,
    })
}

/// Runs Stage C (`SnarkWrapGroth16` or `SnarkWrapPlonk`), writes the exported
/// `EvmProofFixture` JSON to disk, and returns standardized [`RunMetrics`].
///
/// Prover backend selection honors `SP1_PROVER`:
/// - `network` or `hosted`: Succinct Prover Network (reads `NETWORK_PRIVATE_KEY` or `SP1_PRIVATE_KEY`)
/// - `mock`: SP1 mock prover for dry-run pipeline verification
/// - `cpu` or unset: local CPU SNARK wrapper
///
/// # Errors
///
/// Returns an error if `args.mode` is not a Stage C mode, `SP1_PROVER` is unrecognized,
/// network credentials are missing, proving/verification fails, or writing the fixture fails.
pub async fn run_snark_wrap(
    args: &RunnerCliArgs,
    elf: Elf,
    payload: &WorkloadPayload,
) -> Result<RunMetrics, String> {
    let system = SnarkSystem::from_proving_mode(args.mode)?;
    let backend = env::var(ENV_SP1_PROVER)
        .unwrap_or_else(|_| SP1_PROVER_CPU.to_string())
        .to_ascii_lowercase();

    let outcome = match backend.as_str() {
        SP1_PROVER_NETWORK => {
            let private_key = read_network_private_key()?;
            let client = ProverClient::builder()
                .network()
                .private_key(&private_key)
                .build()
                .await;
            prove_and_verify_snark(&client, elf, payload, system).await?
        }
        SP1_PROVER_HOSTED => {
            let private_key = read_network_private_key()?;
            let client = ProverClient::builder()
                .network()
                .hosted()
                .private_key(&private_key)
                .build()
                .await;
            prove_and_verify_snark(&client, elf, payload, system).await?
        }
        SP1_PROVER_MOCK => {
            let client = ProverClient::builder().mock().build().await;
            prove_and_verify_snark(&client, elf, payload, system).await?
        }
        SP1_PROVER_CPU => {
            let client = ProverClient::builder().cpu().build().await;
            prove_and_verify_snark(&client, elf, payload, system).await?
        }
        other => {
            return Err(format!(
                "Unsupported `{ENV_SP1_PROVER}` value '{other}': expected `{SP1_PROVER_CPU}`, `{SP1_PROVER_NETWORK}`, `{SP1_PROVER_HOSTED}`, or `{SP1_PROVER_MOCK}`"
            ));
        }
    };

    let fixture = build_evm_fixture(args, &outcome);
    let fixture_path = resolve_proof_fixture_path(args, system);
    fixture.write_to_path(&fixture_path)?;

    Ok(build_wrap_metrics(args, &outcome))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_fixture_and_stage_c_metrics() {
        let args = RunnerCliArgs::parse_from_iter([
            "--workload",
            "w2",
            "--batch-n",
            "16",
            "--bits",
            "32",
            "--policy",
            "p2",
            "--mode",
            "plonk",
        ])
        .expect("CLI args should parse");

        let expected_vkey = [0xAA_u8; 32];
        let expected_journal = vec![0xBB_u8; 36];
        let expected_proof = vec![0xCC_u8; 260];
        let expected_wrap_ms = 12_345.5_f64;
        let expected_verify_ms = 22.25_f64;

        let outcome = SnarkWrapOutcome {
            exec: ExecOutcome {
                public_values: expected_journal.clone(),
                cycles_user: 50_000,
                cycles_predicate: 40_000,
                cycles_padded: 65_536,
                shards: 1,
                exec_ms: 15.0,
            },
            system: SnarkSystem::Plonk,
            wrap_ms: expected_wrap_ms,
            verify_ms: expected_verify_ms,
            vkey_bytes: expected_vkey,
            evm_proof_bytes: expected_proof.clone(),
        };

        let fixture = build_evm_fixture(&args, &outcome);
        assert_eq!(fixture.vm, VM_NAME);
        assert_eq!(fixture.proving_system, PROVING_SYSTEM_PLONK);
        assert!(fixture.vkey.starts_with("0x"));
        assert!(fixture.public_values.starts_with("0x"));
        assert!(fixture.proof.starts_with("0x"));

        let metrics = build_wrap_metrics(&args, &outcome);
        assert_eq!(metrics.mode, ProvingMode::SnarkWrapPlonk);
        assert_eq!(metrics.evm_proof_bytes, expected_proof.len());
        assert_eq!(metrics.core_proof_bytes, NO_PROOF_BYTES);
        assert_eq!(metrics.journal_bytes, expected_journal.len());
        assert!((metrics.wrap_ms - expected_wrap_ms).abs() < f64::EPSILON);
        assert!((metrics.verify_ms - expected_verify_ms).abs() < f64::EPSILON);
        assert!((metrics.prove_ms - UNMEASURED_TIME_MS).abs() < f64::EPSILON);
    }
}
