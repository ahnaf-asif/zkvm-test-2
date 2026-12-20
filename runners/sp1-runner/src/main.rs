mod constants;
mod elf;
mod exec;

use std::process::ExitCode;

use bench_common::{ProvingMode, RunMetrics, RunnerCliArgs};

fn emit_metrics(args: &RunnerCliArgs, metrics: &RunMetrics) -> Result<(), String> {
    if let Some(ref json_path) = args.output_json {
        metrics.write_json(json_path)?;
    }
    if let Some(ref csv_path) = args.output_csv {
        metrics.append_csv(csv_path)?;
    }

    let rendered = serde_json::to_string_pretty(metrics)
        .map_err(|err| format!("Failed to format RunMetrics JSON for stdout: {err}"))?;
    println!("{rendered}");
    Ok(())
}

async fn run() -> Result<(), String> {
    let args = RunnerCliArgs::parse_from_env()?;
    let payload = args.load_or_generate_payload()?;

    let metrics = match args.mode {
        ProvingMode::ExecOnly => {
            let guest_elf = elf::load_guest_elf(args.precompiles_enabled)?;
            exec::run_exec_only(&args, guest_elf, &payload).await?
        }
        ProvingMode::CoreProve => {
            return Err(
                "ProvingMode::CoreProve is not yet implemented for sp1-runner (tracked in Issue #2.3 / #11)"
                    .to_string(),
            );
        }
        ProvingMode::SnarkWrapGroth16 | ProvingMode::SnarkWrapPlonk => {
            return Err(
                "SNARK wrapping modes are not yet implemented for sp1-runner (tracked in Issue #2.4 / #12)"
                    .to_string(),
            );
        }
    };

    emit_metrics(&args, &metrics)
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
