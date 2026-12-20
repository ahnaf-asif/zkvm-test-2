"""Unit and end-to-end rendering tests for the figures4papers plotting layer."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from plotting.constants import ALL_GRAPH_IDS, GRAPH_FILENAMES  # noqa: E402
from plotting.data_loader import (  # noqa: E402
    aggregate_mean_std,
    filter_core_prove_rows,
    filter_ok_rows,
    filter_oom_rows,
    load_evm_csv,
    load_offchain_csv,
    ordered_present_vms,
)
from plotting.demo_data import (  # noqa: E402
    generate_demo_evm_df,
    generate_demo_offchain_df,
)
from plotting.graphs_evm import (  # noqa: E402
    plot_graph_1_evm_gas,
    plot_graph_2_amortized_gas,
)
from plotting.graphs_hardware import (  # noqa: E402
    plot_graph_5_ram_ceiling,
    plot_graph_6_precompile_vs_bigint,
)
from plotting.graphs_scaling import (  # noqa: E402
    plot_graph_3_prover_latency,
    plot_graph_4_bit_width_sensitivity,
)
from plotting.record_row import (  # noqa: E402
    OOM_FALLBACK_MB,
    append_measured_row,
    parse_args as parse_record_args,
    parse_peak_rss_mb,
)
from plotting.style import (  # noqa: E402
    create_subplots,
    finalize_figure,
    make_grouped_bar,
    make_trend,
)

CLI_SCRIPT = SCRIPTS_DIR / "05_plot_figures.py"
TEST_EXPORT_FORMATS = ("pdf", "png")


class TestPlottingLayer(unittest.TestCase):
    """Verifies style validation, CSV loading, single-VM support, and Graphs 1-6."""

    def test_csv_roundtrip_and_aggregation(self) -> None:
        offchain_demo = generate_demo_offchain_df()
        evm_demo = generate_demo_evm_df()

        with tempfile.TemporaryDirectory() as tmp:
            off_path = Path(tmp) / "offchain.csv"
            evm_path = Path(tmp) / "evm.csv"
            offchain_demo.to_csv(off_path, index=False)
            evm_demo.to_csv(evm_path, index=False)

            loaded_off = load_offchain_csv([off_path])
            loaded_evm = load_evm_csv([evm_path])

            self.assertEqual(len(loaded_off), len(offchain_demo))
            self.assertEqual(len(loaded_evm), len(evm_demo))
            self.assertGreater(len(filter_ok_rows(loaded_off)), 0)
            self.assertGreater(len(filter_oom_rows(loaded_off)), 0)
            self.assertEqual(
                ordered_present_vms(loaded_off),
                ["sp1", "risc0", "pico", "jolt", "nexus"],
            )

            agg = aggregate_mean_std(
                filter_ok_rows(loaded_off),
                group_cols=("vm", "workload", "batch_n"),
                value_col="prove_s",
            )
            self.assertFalse(agg["std"].isna().any())

    def test_style_validation_rejects_mismatched_lengths_and_bad_formats(self) -> None:
        fig, axes = create_subplots(1, 1)
        with self.assertRaises(ValueError):
            make_trend(axes[0], [1, 2, 3], [[1.0, 2.0]], ["bad"])
        with self.assertRaises(ValueError):
            make_grouped_bar(axes[0], ["A", "B"], [[1.0]], ["bad"])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                finalize_figure(fig, Path(tmp) / "bad", formats=["bmp"])

    def test_single_vm_sp1_only_renders_all_six_graphs(self) -> None:
        off_sp1 = generate_demo_offchain_df()
        off_sp1 = off_sp1[off_sp1["vm"] == "sp1"].copy()
        evm_sp1 = generate_demo_evm_df()
        evm_sp1 = evm_sp1[evm_sp1["vm"] == "sp1"].copy()

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            paths = []
            paths.extend(plot_graph_1_evm_gas(evm_sp1, out_dir, TEST_EXPORT_FORMATS))
            paths.extend(plot_graph_2_amortized_gas(evm_sp1, out_dir, TEST_EXPORT_FORMATS))
            paths.extend(plot_graph_3_prover_latency(off_sp1, out_dir, TEST_EXPORT_FORMATS))
            paths.extend(
                plot_graph_4_bit_width_sensitivity(off_sp1, out_dir, TEST_EXPORT_FORMATS)
            )
            paths.extend(plot_graph_5_ram_ceiling(off_sp1, out_dir, TEST_EXPORT_FORMATS))
            paths.extend(
                plot_graph_6_precompile_vs_bigint(off_sp1, out_dir, TEST_EXPORT_FORMATS)
            )

            self.assertEqual(
                len(paths), len(ALL_GRAPH_IDS) * len(TEST_EXPORT_FORMATS)
            )
            for path in paths:
                self.assertTrue(path.exists(), f"Missing output file: {path}")
                self.assertGreater(path.stat().st_size, 0)

    def test_cli_demo_end_to_end_creates_all_six_pdf_and_png_figures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            result = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    "--demo",
                    "--out-dir",
                    str(out_dir),
                    "--formats",
                    "pdf",
                    "png",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                f"CLI failed with stderr:\n{result.stderr}",
            )
            for gid in ALL_GRAPH_IDS:
                for ext in TEST_EXPORT_FORMATS:
                    expected = out_dir / f"{GRAPH_FILENAMES[gid]}.{ext}"
                    self.assertTrue(expected.exists(), f"Missing {expected}")
                    self.assertGreater(expected.stat().st_size, 0)

    def test_mixed_exec_only_zeros_do_not_dilute_core_prove_metrics(self) -> None:
        core_df = generate_demo_offchain_df()
        exec_copy = core_df[core_df["status"] == "OK"].copy()
        exec_copy["mode"] = "ExecOnly"
        exec_copy["prove_ms"] = 0.0
        exec_copy["prove_s"] = 0.0

        import pandas as pd

        mixed = pd.concat([core_df, exec_copy], ignore_index=True)
        filtered = filter_core_prove_rows(filter_ok_rows(mixed))
        expected_core = filter_core_prove_rows(filter_ok_rows(core_df))
        self.assertEqual(len(filtered), len(expected_core))
        self.assertTrue((filtered["prove_s"] > 0.0).all())

    def test_cli_filter_flags_render_selected_subset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            result = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    "--demo",
                    "--graphs",
                    "3",
                    "4",
                    "5",
                    "6",
                    "--workload",
                    "W2",
                    "--range-batch-n",
                    "16",
                    "--w4-hash-alg",
                    "sha256",
                    "--out-dir",
                    str(out_dir),
                    "--formats",
                    "png",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, f"CLI failed:\n{result.stderr}")
            for gid in (3, 4, 5, 6):
                self.assertTrue((out_dir / f"{GRAPH_FILENAMES[gid]}.png").exists())

    def test_record_row_parses_macos_linux_rss_and_synthesizes_oom(self) -> None:
        macos_sample = "  1073741824  maximum resident set size\n"
        linux_sample = "\tMaximum resident set size (kbytes): 2097152\n"
        self.assertAlmostEqual(parse_peak_rss_mb(macos_sample), 1024.0)
        self.assertAlmostEqual(parse_peak_rss_mb(linux_sample), 2048.0)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            missing_json = tmp_dir / "killed.json"
            mem_log = tmp_dir / "mem.log"
            csv_out = tmp_dir / "out.csv"
            mem_log.write_text(macos_sample)

            args = parse_record_args(
                [
                    "--json-in",
                    str(missing_json),
                    "--mem-log",
                    str(mem_log),
                    "--csv-out",
                    str(csv_out),
                    "--exit-code",
                    "137",
                    "--workload",
                    "w4a",
                    "--batch-n",
                    "64",
                ]
            )
            row = append_measured_row(args)
            self.assertEqual(row["workload"], "W4")
            self.assertEqual(row["status"], "OOM")
            self.assertEqual(row["peak_rss_mb"], OOM_FALLBACK_MB)
            loaded = load_offchain_csv([csv_out])
            self.assertEqual(len(filter_oom_rows(loaded)), 1)


if __name__ == "__main__":
    unittest.main()
