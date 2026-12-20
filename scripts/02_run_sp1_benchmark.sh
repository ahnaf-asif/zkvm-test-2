#!/usr/bin/env bash
# End-to-End SP1 Live Testing, Real Benchmark Collection & Graph Generation Script.
# Automates documentation/SP1_TESTING_AND_BENCHMARK_PLAYBOOK.md in one command:
#   Phase 0: Preflight checks (rustc, protoc, cargo-prove, Python .venv)
#   Phase 1: Deterministic input generation + release builds (host + 2 isolated guests)
#   Phase 2: Stage A (ExecOnly) verification & precompile speedup check across W1-W5
#   Phase 3: Stage B (CoreProve) sweep + OS peak RSS -> results/sp1_offchain_real.csv
#   Phase 4: Optional Stage C (Groth16/PLONK) wrapping -> evm-profiler/proofs/
#   Phase 5: Real publication graph rendering (Graphs 3-6, plus 1-2 if --evm-csv given)
set -euo pipefail

# ---------------------------------------------------------------------------
# Named constants (zero magic numbers)
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
readonly SCRIPT_DIR ROOT_DIR
readonly RUNNER_BIN="${ROOT_DIR}/target/release/sp1-runner"
readonly VENV_PYTHON="${ROOT_DIR}/.venv/bin/python"
readonly VENV_PIP="${ROOT_DIR}/.venv/bin/pip"
readonly RECORD_ROW_PY="${ROOT_DIR}/scripts/plotting/record_row.py"
readonly PLOT_SCRIPT_PY="${ROOT_DIR}/scripts/05_plot_figures.py"
readonly GUEST_UNPATCHED_DIR="${ROOT_DIR}/runners/sp1-runner/guest-unpatched"
readonly GUEST_PRECOMPILED_DIR="${ROOT_DIR}/runners/sp1-runner/guest-precompiled"
readonly ELF_REL_SUBPATH="target/elf-compilation/riscv64im-succinct-zkvm-elf/release"
readonly DEFAULT_UNPATCHED_ELF="${GUEST_UNPATCHED_DIR}/${ELF_REL_SUBPATH}/sp1-guest-unpatched"
readonly DEFAULT_PRECOMPILED_ELF="${GUEST_PRECOMPILED_DIR}/${ELF_REL_SUBPATH}/sp1-guest-precompiled"
readonly RESULTS_DIR="${ROOT_DIR}/results"
readonly STAGE_A_CSV="${RESULTS_DIR}/sp1_stage_a_exec.csv"
readonly STAGE_B_CSV="${RESULTS_DIR}/sp1_offchain_real.csv"
readonly STAGE_C_CSV="${RESULTS_DIR}/sp1_stage_c_real.csv"
readonly DEFAULT_FIGURES_DIR="${RESULTS_DIR}/figures/sp1_real"
readonly MPL_CACHE_DIR="/tmp/mpl_cache_zkvm_tr2"
readonly TMP_PREFIX="/tmp/sp1_bench_$$"

readonly DEFAULT_PROFILE="quick"
readonly DEFAULT_STAGE_C="none"
readonly QUICK_INPUT_SUITE="smoke"
readonly PAPER_INPUT_SUITE="stage-b"
readonly QUICK_WARMUP_RUNS=0
readonly QUICK_MEASURED_REPS=1
readonly PAPER_WARMUP_RUNS=1
readonly PAPER_MEASURED_REPS=10
readonly QUICK_RANGE_BATCH_N=4
readonly PAPER_RANGE_BATCH_N=16
readonly QUICK_W4_BATCH_N=4
readonly PAPER_W4_BATCH_N=8
readonly W1_SANITY_BATCH_N=4
readonly W1_CANDIDATES_BINARY=1
readonly W1_CANDIDATES_ONEHOT=4
readonly W2_DEFAULT_BITS=32
readonly W2_SANITY_BATCH_N=16
readonly W3_SANITY_BATCH_N=8
readonly W3_DEFAULT_ALLOWLIST=64
readonly W4_DEFAULT_DEPTH=8
readonly W5_BATCH_N=1
readonly W5_SANITY_BITS=256
readonly STAGE_C_MOCK_BATCH_N=16

readonly QUICK_W2_BATCHES=(1 2 4 8 16)
readonly PAPER_W2_BATCHES=(1 2 4 8 16 32 64)
readonly RANGE_BIT_WIDTHS=(8 16 32 64 96 120)
readonly QUICK_W5_BITS=(256 512 1024)
readonly PAPER_W5_BITS=(256 512 1024 2048)
readonly STAGE_C_NETWORK_BATCHES=(1 4 16 64)

PROFILE="${DEFAULT_PROFILE}"
STAGE_C_MODE="${DEFAULT_STAGE_C}"
FIGURES_DIR="${DEFAULT_FIGURES_DIR}"
EVM_CSV=""
SKIP_BUILD=0
SKIP_STAGE_A=0
SKIP_STAGE_B=0
SKIP_PLOTS=0
CUSTOM_REPS=""
CUSTOM_WARMUP=""

usage() {
  cat <<'EOF'
Usage: ./scripts/02_run_sp1_benchmark.sh [OPTIONS]

Automates SP1 guest compilation, Stage A (ExecOnly), Stage B (CoreProve + Peak RAM),
optional Stage C (Groth16/PLONK), and real publication graph generation.

Options:
  --profile <quick|paper>       'quick' (default, 1 rep, n<=16) or 'paper' (1+10 reps, n<=64)
  --stage-c <none|mock|network> Run Stage C SNARK wrapping (default: none)
  --evm-csv <path>              Optional 9-column EVM gas CSV to also render Graphs 1 & 2
  --out-dir <dir>               Output directory for rendered PDF/PNG figures
  --reps <N>                    Override measured repetitions per Stage B config
  --warmup <N>                  Override warm-up runs per Stage B config
  --skip-build                  Skip input generation and Rust/SP1 guest compilation
  --skip-stage-a                Skip Stage A (ExecOnly) sanity checks
  --skip-stage-b                Skip Stage B (CoreProve) sweep (reuses existing CSV)
  --skip-plots                  Skip scripts/05_plot_figures.py rendering
  -h, --help                    Show this help message
EOF
}

cleanup() { rm -f "${TMP_PREFIX}_run.json" "${TMP_PREFIX}_mem.log"; }
trap cleanup EXIT

require_val() {
  if [[ "$2" -lt 2 ]]; then
    printf 'Error: %s requires a value\n' "$1" >&2; usage >&2; exit 1
  fi
}

parse_cli() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --profile) require_val "$1" "$#"; PROFILE="$2"; shift 2 ;;
      --stage-c) require_val "$1" "$#"; STAGE_C_MODE="$2"; shift 2 ;;
      --evm-csv) require_val "$1" "$#"; EVM_CSV="$2"; shift 2 ;;
      --out-dir) require_val "$1" "$#"; FIGURES_DIR="$2"; shift 2 ;;
      --reps) require_val "$1" "$#"; CUSTOM_REPS="$2"; shift 2 ;;
      --warmup) require_val "$1" "$#"; CUSTOM_WARMUP="$2"; shift 2 ;;
      --skip-build) SKIP_BUILD=1; shift ;;
      --skip-stage-a) SKIP_STAGE_A=1; shift ;;
      --skip-stage-b) SKIP_STAGE_B=1; shift ;;
      --skip-plots) SKIP_PLOTS=1; shift ;;
      -h|--help) usage; exit 0 ;;
      *) printf 'Error: unrecognized argument: %s\n' "$1" >&2; usage >&2; exit 1 ;;
    esac
  done
  if [[ "${PROFILE}" != "quick" && "${PROFILE}" != "paper" ]]; then
    printf 'Error: --profile must be quick or paper (got %s)\n' "${PROFILE}" >&2; exit 1
  fi
  if [[ "${STAGE_C_MODE}" != "none" && "${STAGE_C_MODE}" != "mock" && "${STAGE_C_MODE}" != "network" ]]; then
    printf 'Error: --stage-c must be none, mock, or network (got %s)\n' "${STAGE_C_MODE}" >&2; exit 1
  fi
  if [[ -n "${CUSTOM_REPS}" && ! "${CUSTOM_REPS}" =~ ^[1-9][0-9]*$ ]]; then
    printf 'Error: --reps must be a positive integer (got %s)\n' "${CUSTOM_REPS}" >&2; exit 1
  fi
  if [[ -n "${CUSTOM_WARMUP}" && ! "${CUSTOM_WARMUP}" =~ ^[0-9]+$ ]]; then
    printf 'Error: --warmup must be a non-negative integer (got %s)\n' "${CUSTOM_WARMUP}" >&2; exit 1
  fi
}

load_dotenv_if_present() {
  local env_file="${ROOT_DIR}/.env"
  if [[ -f "${env_file}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${env_file}"
    set +a
  fi
}

preflight_checks() {
  printf '=== [Phase 0] Preflight Toolchain Checks ===\n'
  if [[ -d "${HOME}/.sp1/bin" ]]; then export PATH="${HOME}/.sp1/bin:${PATH}"; fi

  local missing=0 bin
  for bin in rustc cargo protoc; do
    if ! command -v "${bin}" >/dev/null 2>&1; then
      printf 'Missing required tool: %s\n' "${bin}" >&2; missing=1
    fi
  done
  if [[ "${SKIP_BUILD}" -eq 0 ]] && ! command -v cargo-prove >/dev/null 2>&1; then
    printf 'Missing cargo-prove (SP1). Install: curl -L https://sp1up.succinct.xyz | bash && sp1up\n' >&2
    missing=1
  fi
  if [[ "${missing}" -ne 0 ]]; then exit 1; fi

  if [[ ! -x "${VENV_PYTHON}" ]]; then
    printf 'Creating Python .venv and installing plotting dependencies...\n'
    python3 -m venv "${ROOT_DIR}/.venv"
    "${VENV_PIP}" install -r "${ROOT_DIR}/scripts/requirements.txt"
  fi
  printf '  rustc: %s | protoc: %s\n' "$(rustc --version)" "$(protoc --version)"
}

build_inputs_and_binaries() {
  if [[ "${SKIP_BUILD}" -eq 1 ]]; then
    printf '=== [Phase 1] Skipping Build (--skip-build) ===\n'; return
  fi
  local input_suite="${QUICK_INPUT_SUITE}"
  if [[ "${PROFILE}" == "paper" ]]; then input_suite="${PAPER_INPUT_SUITE}"; fi

  printf '=== [Phase 1] Generating Inputs (suite=%s) & Compiling SP1 Binaries ===\n' "${input_suite}"
  SUITE="${input_suite}" "${ROOT_DIR}/scripts/01_generate_inputs.sh"
  cargo build --release -p sp1-runner
  (cd "${GUEST_UNPATCHED_DIR}" && cargo prove build)
  (cd "${GUEST_PRECOMPILED_DIR}" && cargo prove build)

  local unpatched_elf="${SP1_ELF_UNPATCHED:-${DEFAULT_UNPATCHED_ELF}}"
  local precomp_elf="${SP1_ELF_PRECOMPILED:-${DEFAULT_PRECOMPILED_ELF}}"
  if [[ ! -f "${unpatched_elf}" ]]; then
    printf 'Error: unpatched ELF missing at %s (or set SP1_ELF_UNPATCHED)\n' "${unpatched_elf}" >&2; exit 1
  fi
  if [[ ! -f "${precomp_elf}" ]]; then
    printf 'Error: precompiled ELF missing at %s (or set SP1_ELF_PRECOMPILED)\n' "${precomp_elf}" >&2; exit 1
  fi
  printf '  Verified both SP1 guest ELFs.\n'
}

run_exec_case() {
  "${RUNNER_BIN}" "$@" --mode exec --output-csv "${STAGE_A_CSV}" >/dev/null
}

run_stage_a() {
  if [[ "${SKIP_STAGE_A}" -eq 1 ]]; then
    printf '=== [Phase 2] Skipping Stage A (--skip-stage-a) ===\n'; return
  fi
  printf '=== [Phase 2] Stage A (ExecOnly) Sanity & Precompile Verification ===\n'
  mkdir -p "${RESULTS_DIR}"
  rm -f "${STAGE_A_CSV}"

  run_exec_case --workload w1 --batch-n "${W1_SANITY_BATCH_N}" --candidates "${W1_CANDIDATES_ONEHOT}" --policy p2
  run_exec_case --workload w2 --batch-n "${W2_SANITY_BATCH_N}" --bits "${W2_DEFAULT_BITS}" --policy p1
  run_exec_case --workload w2 --batch-n "${W2_SANITY_BATCH_N}" --bits "${W2_DEFAULT_BITS}" --policy p2
  run_exec_case --workload w3 --batch-n "${W3_SANITY_BATCH_N}" --allowlist-size "${W3_DEFAULT_ALLOWLIST}" --policy p2
  run_exec_case --workload w4a --batch-n "${QUICK_W4_BATCH_N}" --depth "${W4_DEFAULT_DEPTH}" --policy p2 --precompiles false
  run_exec_case --workload w4a --batch-n "${QUICK_W4_BATCH_N}" --depth "${W4_DEFAULT_DEPTH}" --policy p2 --precompiles true
  run_exec_case --workload w4b --batch-n "${QUICK_W4_BATCH_N}" --depth "${W4_DEFAULT_DEPTH}" --policy p2-keccak --precompiles false
  run_exec_case --workload w4b --batch-n "${QUICK_W4_BATCH_N}" --depth "${W4_DEFAULT_DEPTH}" --policy p2-keccak --precompiles true
  run_exec_case --workload w5 --batch-n "${W5_BATCH_N}" --limb-bits "${W5_SANITY_BITS}" --policy p2
  printf '  Stage A ExecOnly complete -> %s\n' "${STAGE_A_CSV}"
}

measure_single_core_run() {
  local workload="$1" batch_n="$2" param_flag="$3" param_value="$4" precompiles="$5" hash_alg="$6"
  local tmp_json="${TMP_PREFIX}_run.json" tmp_mem="${TMP_PREFIX}_mem.log"
  rm -f "${tmp_json}" "${tmp_mem}"

  local os_name exit_code=0
  os_name="$(uname -s)"
  local time_flag="-v"
  if [[ "${os_name}" == "Darwin" ]]; then time_flag="-l"; fi

  set +e
  /usr/bin/time "${time_flag}" -o "${tmp_mem}" \
    "${RUNNER_BIN}" --workload "${workload}" --batch-n "${batch_n}" \
    "${param_flag}" "${param_value}" --policy p2 --precompiles "${precompiles}" \
    --mode core --output-json "${tmp_json}" >/dev/null
  exit_code=$?
  set -e

  "${VENV_PYTHON}" "${RECORD_ROW_PY}" \
    --json-in "${tmp_json}" --mem-log "${tmp_mem}" --csv-out "${STAGE_B_CSV}" \
    --exit-code "${exit_code}" --vm sp1 --workload "${workload}" --batch-n "${batch_n}" \
    --param-value "${param_value}" --policy HashCommit --hash-alg "${hash_alg}" \
    --precompiles "${precompiles}" --mode CoreProve
  return "${exit_code}"
}

run_core_with_reps() {
  local workload="$1" batch_n="$2" param_flag="$3" param_value="$4" precompiles="$5" hash_alg="$6"
  local warmup_runs="$7" measured_reps="$8" idx warm_exit=0
  for ((idx = 0; idx < warmup_runs; idx++)); do
    set +e
    "${RUNNER_BIN}" --workload "${workload}" --batch-n "${batch_n}" \
      "${param_flag}" "${param_value}" --policy p2 --precompiles "${precompiles}" \
      --mode core >/dev/null
    warm_exit=$?
    set -e
    if [[ "${warm_exit}" -ne 0 ]]; then
      rm -f "${TMP_PREFIX}_run.json" "${TMP_PREFIX}_mem.log"
      "${VENV_PYTHON}" "${RECORD_ROW_PY}" \
        --json-in "${TMP_PREFIX}_run.json" --mem-log "${TMP_PREFIX}_mem.log" --csv-out "${STAGE_B_CSV}" \
        --exit-code "${warm_exit}" --vm sp1 --workload "${workload}" --batch-n "${batch_n}" \
        --param-value "${param_value}" --policy HashCommit --hash-alg "${hash_alg}" \
        --precompiles "${precompiles}" --mode CoreProve
      return "${warm_exit}"
    fi
  done
  for ((idx = 0; idx < measured_reps; idx++)); do
    measure_single_core_run "${workload}" "${batch_n}" "${param_flag}" "${param_value}" "${precompiles}" "${hash_alg}" || return 1
  done
}

run_stage_b() {
  if [[ "${SKIP_STAGE_B}" -eq 1 ]]; then
    printf '=== [Phase 3] Skipping Stage B (--skip-stage-b) ===\n'; return
  fi

  local warmup_runs="${QUICK_WARMUP_RUNS}" measured_reps="${QUICK_MEASURED_REPS}"
  local range_batch_n="${QUICK_RANGE_BATCH_N}" w4_batch_n="${QUICK_W4_BATCH_N}"
  local w2_batches=("${QUICK_W2_BATCHES[@]}") w5_bits=("${QUICK_W5_BITS[@]}")
  if [[ "${PROFILE}" == "paper" ]]; then
    warmup_runs="${PAPER_WARMUP_RUNS}"; measured_reps="${PAPER_MEASURED_REPS}"
    range_batch_n="${PAPER_RANGE_BATCH_N}"; w4_batch_n="${PAPER_W4_BATCH_N}"
    w2_batches=("${PAPER_W2_BATCHES[@]}"); w5_bits=("${PAPER_W5_BITS[@]}")
  fi
  if [[ -n "${CUSTOM_WARMUP}" ]]; then warmup_runs="${CUSTOM_WARMUP}"; fi
  if [[ -n "${CUSTOM_REPS}" ]]; then measured_reps="${CUSTOM_REPS}"; fi

  printf '=== [Phase 3] Stage B (CoreProve) Sweep (profile=%s, warmup=%s, reps=%s) ===\n' \
    "${PROFILE}" "${warmup_runs}" "${measured_reps}"
  mkdir -p "${RESULTS_DIR}"
  rm -f "${STAGE_B_CSV}"

  printf '[3.1] W2 (b=%s) batch sweep (Graphs 3 & 5)...\n' "${W2_DEFAULT_BITS}"
  local n bits limb_bits
  for n in "${w2_batches[@]}"; do
    run_core_with_reps w2 "${n}" --bits "${W2_DEFAULT_BITS}" false Sha256 "${warmup_runs}" "${measured_reps}" || break
  done

  printf '[3.2] Range bit-width sweep at n=%s (Graph 4)...\n' "${range_batch_n}"
  run_core_with_reps w1 "${range_batch_n}" --candidates "${W1_CANDIDATES_BINARY}" false Sha256 "${warmup_runs}" "${measured_reps}" || true
  for bits in "${RANGE_BIT_WIDTHS[@]}"; do
    if [[ "${bits}" -eq "${W2_DEFAULT_BITS}" ]]; then continue; fi
    run_core_with_reps w2 "${range_batch_n}" --bits "${bits}" false Sha256 "${warmup_runs}" "${measured_reps}" || true
  done

  printf '[3.3] W4 precompile vs W5 BigInt sweep (Graph 6)...\n'
  run_core_with_reps w4a "${w4_batch_n}" --depth "${W4_DEFAULT_DEPTH}" false Sha256 "${warmup_runs}" "${measured_reps}" || true
  run_core_with_reps w4a "${w4_batch_n}" --depth "${W4_DEFAULT_DEPTH}" true Sha256 "${warmup_runs}" "${measured_reps}" || true
  if [[ "${PROFILE}" == "paper" ]]; then
    run_core_with_reps w4b "${w4_batch_n}" --depth "${W4_DEFAULT_DEPTH}" false Keccak256 "${warmup_runs}" "${measured_reps}" || true
    run_core_with_reps w4b "${w4_batch_n}" --depth "${W4_DEFAULT_DEPTH}" true Keccak256 "${warmup_runs}" "${measured_reps}" || true
  fi
  for limb_bits in "${w5_bits[@]}"; do
    run_core_with_reps w5 "${W5_BATCH_N}" --limb-bits "${limb_bits}" false Sha256 "${warmup_runs}" "${measured_reps}" || break
  done
  printf '  Stage B CoreProve complete -> %s\n' "${STAGE_B_CSV}"
}

run_stage_c() {
  if [[ "${STAGE_C_MODE}" == "none" ]]; then
    printf '=== [Phase 4] Skipping Stage C (--stage-c none) ===\n'; return
  fi
  printf '=== [Phase 4] Stage C SNARK Wrapping (backend=%s) ===\n' "${STAGE_C_MODE}"
  mkdir -p "${RESULTS_DIR}"
  rm -f "${STAGE_C_CSV}"

  if [[ "${STAGE_C_MODE}" == "mock" ]]; then
    SP1_PROVER=mock "${RUNNER_BIN}" --workload w2 --batch-n "${STAGE_C_MOCK_BATCH_N}" \
      --bits "${W2_DEFAULT_BITS}" --policy p2 --mode groth16 --output-csv "${STAGE_C_CSV}" >/dev/null
  else
    if [[ -z "${NETWORK_PRIVATE_KEY:-}" && -z "${SP1_PRIVATE_KEY:-}" ]]; then
      printf 'Error: --stage-c network requires NETWORK_PRIVATE_KEY or SP1_PRIVATE_KEY\n' >&2; exit 1
    fi
    local n policy
    for n in "${STAGE_C_NETWORK_BATCHES[@]}"; do
      for policy in p1 p2; do
        SP1_PROVER=network "${RUNNER_BIN}" --workload w2 --batch-n "${n}" --bits "${W2_DEFAULT_BITS}" \
          --policy "${policy}" --mode groth16 --output-csv "${STAGE_C_CSV}" >/dev/null
        SP1_PROVER=network "${RUNNER_BIN}" --workload w2 --batch-n "${n}" --bits "${W2_DEFAULT_BITS}" \
          --policy "${policy}" --mode plonk --output-csv "${STAGE_C_CSV}" >/dev/null
      done
    done
  fi
  printf '  Stage C complete -> %s\n' "${STAGE_C_CSV}"
}

render_figures() {
  if [[ "${SKIP_PLOTS}" -eq 1 ]]; then
    printf '=== [Phase 5] Skipping Graph Rendering (--skip-plots) ===\n'; return
  fi
  local range_batch_n="${QUICK_RANGE_BATCH_N}"
  if [[ "${PROFILE}" == "paper" ]]; then range_batch_n="${PAPER_RANGE_BATCH_N}"; fi

  printf '=== [Phase 5] Rendering Real SP1 Graphs -> %s ===\n' "${FIGURES_DIR}"
  mkdir -p "${MPL_CACHE_DIR}"
  local plot_cmd=(
    "${VENV_PYTHON}" "${PLOT_SCRIPT_PY}"
    --offchain-csv "${STAGE_B_CSV}" --workload W2 --range-batch-n "${range_batch_n}"
    --w4-hash-alg sha256 --out-dir "${FIGURES_DIR}" --formats pdf png
  )
  if [[ -n "${EVM_CSV}" && -f "${EVM_CSV}" ]]; then
    plot_cmd+=(--evm-csv "${EVM_CSV}" --graphs all)
  else
    plot_cmd+=(--graphs 3 4 5 6)
  fi
  MPLCONFIGDIR="${MPL_CACHE_DIR}" "${plot_cmd[@]}"
}

main() {
  cd "${ROOT_DIR}"
  parse_cli "$@"
  load_dotenv_if_present
  preflight_checks
  build_inputs_and_binaries
  run_stage_a
  run_stage_b
  run_stage_c
  render_figures
  printf '\n=== SP1 Live Benchmark Pipeline Complete ===\n'
  printf '  Stage A CSV : %s\n  Stage B CSV : %s\n  Figures Dir : %s\n' \
    "${STAGE_A_CSV}" "${STAGE_B_CSV}" "${FIGURES_DIR}"
}

main "$@"
