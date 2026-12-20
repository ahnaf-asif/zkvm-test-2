mod constants;
mod elf;
mod exec;
mod fixture;
mod prove;
mod status;
mod wrap;

use std::process::ExitCode;

use bench_common::{ProvingMode, RunMetrics, RunnerCliArgs};

async fn execute_mode(args: &RunnerCliArgs) -> Result<RunMetrics, String> {
    let payload = args.load_or_generate_payload()?;
    let guest_elf = elf::load_guest_elf(args.precompiles_enabled)?;

    match args.mode {
        ProvingMode::ExecOnly => exec::run_exec_only(args, guest_elf, &payload).await,
        ProvingMode::CoreProve => prove::run_core_prove(args, guest_elf, &payload).await,
        ProvingMode::SnarkWrapGroth16 | ProvingMode::SnarkWrapPlonk => {
            wrap::run_snark_wrap(args, guest_elf, &payload).await
        }
    }
}

async fn run() -> Result<(), String> {
    let args = RunnerCliArgs::parse_from_env()?;

    match execute_mode(&args).await {
        Ok(metrics) => status::emit_metrics(&args, &metrics, true),
        Err(err) => {
            let failure_status = status::classify_error_status(&err);
            let failure_metrics = status::build_failure_metrics(&args, failure_status);
            if let Err(io_err) = status::emit_metrics(&args, &failure_metrics, false) {
                eprintln!("sp1-runner warning: failed to record failure metrics: {io_err}");
            }
            Err(err)
        }
    }
}

#[tokio::main]
async fn main() -> ExitCode {
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(err) => {
            eprintln!("sp1-runner error: {err}");
            ExitCode::FAILURE
        }
    }
}
