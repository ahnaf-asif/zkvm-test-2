// SP1 Precompile-Accelerated Guest (Syscall-accelerated SHA-256 & Keccak-256)
#![no_main]
sp1_zkvm::entrypoint!(main);

use workloads_core::{execute_workload, WorkloadPayload};

const CYCLE_TRACKER_PREDICATE_LABEL: &str = "predicate";

pub fn main() {
    let payload: WorkloadPayload = sp1_zkvm::io::read();
    println!("cycle-tracker-report-start: {CYCLE_TRACKER_PREDICATE_LABEL}");
    let journal = execute_workload(&payload);
    println!("cycle-tracker-report-end: {CYCLE_TRACKER_PREDICATE_LABEL}");
    sp1_zkvm::io::commit_slice(&journal);
}
