//! Foundry [`EvmProofFixture`] naming and construction for SP1 Stage C outputs.

use std::path::PathBuf;

use bench_common::{hash_alg_slug, policy_slug, EvmProofFixture, RunnerCliArgs, WorkloadKind};

use crate::constants::{PROOF_FIXTURE_EXTENSION, VM_NAME};
use crate::wrap::{SnarkSystem, SnarkWrapOutcome};

/// Resolves the output path for the exported [`EvmProofFixture`] JSON file.
///
/// Uses `--proof-out` when provided; otherwise writes a deterministic filename inside
/// `args.config.paths.proofs_dir` (e.g., `evm-profiler/proofs/sp1_w2_n64_b32_p2_groth16.json`).
#[must_use]
pub fn resolve_proof_fixture_path(args: &RunnerCliArgs, system: SnarkSystem) -> PathBuf {
    if let Some(ref explicit) = args.proof_out {
        return explicit.clone();
    }

    let param_tag = match args.workload {
        WorkloadKind::W1Voting => format!("k{}", args.param_value),
        WorkloadKind::W2Auction => format!("b{}", args.param_value),
        WorkloadKind::W3Allowlist => format!("m{}", args.param_value),
        WorkloadKind::W4Merkle => format!("d{}", args.param_value),
        WorkloadKind::W5BigInt => format!("l{}", args.param_value),
    };

    let policy_tag = policy_slug(args.policy);
    let system_tag = system.slug();
    let filename = match args.workload {
        WorkloadKind::W4Merkle => format!(
            "{VM_NAME}_{}_{}_n{}_{param_tag}_{policy_tag}_{system_tag}.{PROOF_FIXTURE_EXTENSION}",
            args.workload.slug(),
            hash_alg_slug(args.hash_alg),
            args.batch_n,
        ),
        _ => format!(
            "{VM_NAME}_{}_n{}_{param_tag}_{policy_tag}_{system_tag}.{PROOF_FIXTURE_EXTENSION}",
            args.workload.slug(),
            args.batch_n,
        ),
    };

    args.config.paths.proofs_dir.join(filename)
}

/// Constructs a Foundry-compatible [`EvmProofFixture`] from a [`SnarkWrapOutcome`].
#[must_use]
pub fn build_evm_fixture(args: &RunnerCliArgs, outcome: &SnarkWrapOutcome) -> EvmProofFixture {
    EvmProofFixture::new(
        VM_NAME,
        outcome.system.slug(),
        args.workload,
        args.batch_n,
        args.param_value,
        args.policy,
        args.hash_alg,
        &outcome.vkey_bytes,
        &outcome.exec.public_values,
        &outcome.evm_proof_bytes,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resolves_canonical_and_explicit_fixture_paths() {
        let args = RunnerCliArgs::parse_from_iter([
            "--workload",
            "w2",
            "--batch-n",
            "64",
            "--bits",
            "32",
            "--policy",
            "p2",
            "--mode",
            "groth16",
        ])
        .expect("CLI args should parse");

        assert_eq!(
            resolve_proof_fixture_path(&args, SnarkSystem::Groth16),
            PathBuf::from("evm-profiler/proofs/sp1_w2_n64_b32_p2_groth16.json")
        );

        let override_args = RunnerCliArgs::parse_from_iter([
            "--workload",
            "w4b",
            "--batch-n",
            "16",
            "--mode",
            "plonk",
            "--proof-out",
            "/tmp/custom_fixture.json",
        ])
        .expect("CLI args with --proof-out should parse");

        assert_eq!(
            resolve_proof_fixture_path(&override_args, SnarkSystem::Plonk),
            PathBuf::from("/tmp/custom_fixture.json")
        );
    }

    #[test]
    fn resolves_canonical_paths_across_all_five_workloads() {
        let cases = [
            (
                [
                    "--workload",
                    "w1",
                    "--batch-n",
                    "4",
                    "--candidates",
                    "4",
                    "--policy",
                    "p1",
                ],
                SnarkSystem::Groth16,
                "evm-profiler/proofs/sp1_w1_n4_k4_p1_groth16.json",
            ),
            (
                [
                    "--workload",
                    "w3",
                    "--batch-n",
                    "16",
                    "--allowlist-size",
                    "64",
                    "--policy",
                    "p2",
                ],
                SnarkSystem::Plonk,
                "evm-profiler/proofs/sp1_w3_n16_m64_p2_plonk.json",
            ),
            (
                [
                    "--workload",
                    "w4a",
                    "--batch-n",
                    "8",
                    "--depth",
                    "8",
                    "--policy",
                    "p2",
                ],
                SnarkSystem::Groth16,
                "evm-profiler/proofs/sp1_w4_sha256_n8_d8_p2_groth16.json",
            ),
            (
                [
                    "--workload",
                    "w4b",
                    "--batch-n",
                    "8",
                    "--depth",
                    "8",
                    "--policy",
                    "p2-keccak",
                ],
                SnarkSystem::Plonk,
                "evm-profiler/proofs/sp1_w4_keccak256_n8_d8_p2k_plonk.json",
            ),
            (
                [
                    "--workload",
                    "w5",
                    "--batch-n",
                    "2",
                    "--limb-bits",
                    "256",
                    "--policy",
                    "p2",
                ],
                SnarkSystem::Groth16,
                "evm-profiler/proofs/sp1_w5_n2_l256_p2_groth16.json",
            ),
        ];

        for (flags, system, expected_path) in cases {
            let args = RunnerCliArgs::parse_from_iter(flags).expect("CLI args should parse");
            assert_eq!(
                resolve_proof_fixture_path(&args, system),
                PathBuf::from(expected_path)
            );
        }
    }
}
