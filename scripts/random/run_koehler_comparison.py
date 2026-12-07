#!/usr/bin/env python3
"""
Full Pipeline Script: Koehler (egg-rise) vs. Dull Language Benchmark Comparison.

Automates the entire end-to-end evaluation:
  1. (Optional) Re-runs the official egg-rise benchmarks for the 12 fixed-size
     cases (Table 5.3 in PhD thesis) and stores outputs in benches/koehler_upstream_results/
  2. Runs the corresponding Dull benchmark suites via:
       BENCH_MODE=koehler_all cargo bench
  3. Extracts aligned comparison metrics into report/koehler_vs_egg_rise.csv
  4. Generates publication-ready plots including:
       - report/koehler_reduction_cases_4panel.svg
       - report/koehler_fission_cases_4panel.svg
       - report/koehler_binomial_cases_4panel.svg
       - report/koehler_enodes_comparison.svg
       - report/koehler_runtime_comparison.svg
       - report/koehler_plots.tex & report/koehler_summary_table.tex
"""

import argparse
import os
import re
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Auto-activate local .venv if needed
try:
    import matplotlib
except ImportError:
    venv_py = os.path.join(REPO_ROOT, ".venv", "bin", "python3")
    if os.path.exists(venv_py) and sys.executable != venv_py:
        os.execv(venv_py, [venv_py] + sys.argv)

DEFAULT_EGG_CANDIDATES = [
    os.path.join(REPO_ROOT, "..", "egg-rise"),
    os.path.expanduser("~/Documents/UniTU/Thesis/egg-rise"),
]

KOEHLER_GOALS = [
    "lambda-compose-many",
    "map-fission-fusion",
    "base-to-scanline",
]

SUBSTITUTIONS = ["extraction", "explicit"]
BINDINGS = ["DeBruijn", "name"]


def banner(title: str):
    print("\n" + "=" * 78)
    print(f"  {title}")
    print("=" * 78 + "\n")


def find_egg_rise_repo(user_path: str = None) -> str:
    if user_path and os.path.isdir(user_path):
        return os.path.abspath(user_path)
    for c in DEFAULT_EGG_CANDIDATES:
        if os.path.isdir(c):
            return os.path.abspath(c)
    return None


def run_eggrise_benchmarks(egg_repo: str, out_dir: str, timeout_secs: int = 120):
    banner(f"Step 1: Running official egg-rise benchmarks ({timeout_secs}s timeout)")
    os.makedirs(out_dir, exist_ok=True)

    # 1. Build egg-rise release binary
    print(f"[*] Building egg-rise in {egg_repo} ...")
    build_res = subprocess.run(
        ["cargo", "build", "--release"],
        cwd=egg_repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if build_res.returncode != 0:
        print(f"[!] Failed to build egg-rise:\n{build_res.stderr}", file=sys.stderr)
        sys.exit(1)

    bin_path = os.path.join(egg_repo, "target", "release", "egg-rise")
    if not os.path.isfile(bin_path):
        print(f"[!] egg-rise binary not found at {bin_path}", file=sys.stderr)
        sys.exit(1)

    total_cases = len(KOEHLER_GOALS) * len(SUBSTITUTIONS) * len(BINDINGS)
    idx = 0

    for goal in KOEHLER_GOALS:
        for subs in SUBSTITUTIONS:
            for bind in BINDINGS:
                idx += 1
                case_id = f"{goal}_{subs}_{bind}"
                dest_file = os.path.join(out_dir, case_id)
                print(f"[{idx:02d}/{total_cases:02d}] Running egg-rise {goal} ({subs}, {bind}) ... ", end="", flush=True)

                t0 = time.time()
                try:
                    res = subprocess.run(
                        [bin_path, goal, subs, bind],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=timeout_secs,
                    )
                    elapsed = time.time() - t0
                    stdout = res.stdout
                    stderr = res.stderr

                    # Save full log
                    with open(dest_file, "w") as f:
                        f.write(f"\n-------\n- goal:         {goal}\n- substitution: {subs}\n- binding:      {bind}\n-------\n\n")
                        f.write(stdout)
                        if stderr:
                            f.write("\n" + stderr)

                    if 'Other("Done")' in stdout:
                        m_nodes = re.search(r"Egraph size:\s*([0-9]+)\s*nodes", stdout)
                        nodes_str = f"{m_nodes.group(1)} nodes" if m_nodes else "Solved"
                        print(f"✔ Solved ({elapsed:.2f}s, {nodes_str})")
                    else:
                        print(f"X Exited ({elapsed:.2f}s)")

                except subprocess.TimeoutExpired:
                    elapsed = time.time() - t0
                    print(f"⏱ TIMEOUT (>{timeout_secs}s)")
                    with open(dest_file, "w") as f:
                        f.write(f"\n-------\n- goal:         {goal}\n- substitution: {subs}\n- binding:      {bind}\n-------\n\n")
                        f.write(f"gtimeout: sending signal TERM to command ‘{bin_path}’\n")
                        f.write("Command exited with non-zero status 124\n")
                        f.write(f"{int(elapsed // 60)}:{elapsed % 60:05.2f} [h:]m:s, Timeout\n")


def run_dull_benchmarks():
    banner("Step 2: Running Dull Language Benchmarks (BENCH_MODE=koehler_all)")
    print("[*] Running: BENCH_MODE=koehler_all cargo bench\n")

    env = os.environ.copy()
    env["BENCH_MODE"] = "koehler_all"

    proc = subprocess.run(
        ["cargo", "bench"],
        cwd=REPO_ROOT,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        print("[!] Warning: cargo bench exited with non-zero status.", file=sys.stderr)


def extract_comparison_csv(egg_dir: str, out_csv: str):
    banner("Step 3: Extracting Aligned Comparison Data")
    compare_script = os.path.join(REPO_ROOT, "scripts", "compare_koehler.py")

    cmd = [
        sys.executable,
        compare_script,
        "--egg-dir", egg_dir,
        "--format", "csv",
        "-o", out_csv,
    ]
    subprocess.run(cmd, check=True)

    # Print summary table to console as well
    print("\nSummary Table:")
    subprocess.run([sys.executable, compare_script, "--egg-dir", egg_dir, "--format", "table"], check=True)


def generate_plots():
    banner("Step 4: Generating Publication Plots & LaTeX Tables")
    plot_script = os.path.join(REPO_ROOT, "scripts", "generate_plots.py")
    subprocess.run([sys.executable, plot_script], cwd=REPO_ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(
        description="End-to-end benchmark comparison between egg-rise and Dull for Table 5.3 cases."
    )
    parser.add_argument(
        "--run-eggrise",
        action="store_true",
        help="Re-run the 12 official egg-rise benchmarks from the egg-rise repo. "
             "If omitted, uses existing results in benches/koehler_upstream_results/.",
    )
    parser.add_argument(
        "--egg-repo",
        type=str,
        default=None,
        help="Path to egg-rise repository (default: auto-detected ../egg-rise).",
    )
    parser.add_argument(
        "--egg-dir",
        type=str,
        default=os.path.join(REPO_ROOT, "benches", "koehler_upstream_results"),
        help="Directory containing or receiving egg-rise output logs.",
    )
    parser.add_argument(
        "--egg-timeout",
        type=int,
        default=120,
        help="Timeout in seconds for each egg-rise benchmark (default: 120s).",
    )
    parser.add_argument(
        "--skip-dull",
        action="store_true",
        help="Skip executing 'cargo bench' for Dull (use existing report/cases/).",
    )
    parser.add_argument(
        "--plots-only",
        action="store_true",
        help="Skip all benchmark executions and only re-extract CSV and regenerate plots.",
    )

    args = parser.parse_args()
    csv_out = os.path.join(REPO_ROOT, "report", "koehler_vs_egg_rise.csv")

    # 1. Run egg-rise if requested
    if args.run_eggrise and not args.plots_only:
        egg_repo = find_egg_rise_repo(args.egg_repo)
        if not egg_repo:
            print("[!] Could not locate egg-rise repo. Please specify with --egg-repo <path>", file=sys.stderr)
            sys.exit(1)
        run_eggrise_benchmarks(egg_repo, args.egg_dir, timeout_secs=args.egg_timeout)
    else:
        print(f"[*] Using existing egg-rise results from: {args.egg_dir}")

    # 2. Run Dull benchmarks
    if not args.skip_dull and not args.plots_only:
        run_dull_benchmarks()

    # 3. Align and export comparison CSV
    extract_comparison_csv(args.egg_dir, csv_out)

    # 4. Generate all SVG / PNG plots and LaTeX summaries
    generate_plots()

    banner("All Tasks Completed Successfully!")
    print("Generated files:")
    print("  - 4-Panel Reduction Plot: report/koehler_reduction_cases_4panel.svg (.png)")
    print("  - 4-Panel Fission Plot:   report/koehler_fission_cases_4panel.svg (.png)")
    print("  - 4-Panel Binomial Plot:  report/koehler_binomial_cases_4panel.svg (.png)")
    print("  - Combined State Space:   report/koehler_enodes_comparison.svg")
    print("  - Combined Runtime:       report/koehler_runtime_comparison.svg")
    print("  - LaTeX Tables & Subfigs: report/koehler_summary_table.tex, report/koehler_plots.tex")
    print("  - Markdown Summary Table: report/koehler_summary_table.md")
    print("\nTo view the reduction 4-panel plot:")
    print("  open report/koehler_reduction_cases_4panel.svg\n")


if __name__ == "__main__":
    main()
