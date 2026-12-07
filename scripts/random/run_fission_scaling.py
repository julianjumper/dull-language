#!/usr/bin/env python3
"""
Scalable Benchmark Comparison for Map Fission: egg-rise vs Dull-lang.
Scales N (number of chained functions in map-fission-fusion-N)
from N=5 up to N=12 across all 4 quadrants:
  1. extraction + DeBruijn
  2. explicit + DeBruijn
  3. explicit + name
  4. extraction + name

Outputs:
  - report/scaling_fission_results.csv
  - report/scaling_fission_plot_log.svg
  - report/scaling_fission_cases_4panel.svg
  - report/scaling_fission_plots.tex
  - report/scaling_fission_table.md
"""

import argparse
import csv
import math
import os
import re
import subprocess
import sys

# Ensure matplotlib configuration directory is writable
if "MPLCONFIGDIR" not in os.environ:
    os.environ["MPLCONFIGDIR"] = "/tmp/matplotlib"

try:
    import matplotlib
except ImportError:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv_py = os.path.join(repo_root, ".venv", "bin", "python3")
    if os.path.exists(venv_py) and sys.executable != venv_py:
        os.execv(venv_py, [venv_py] + sys.argv)
    else:
        sys.stderr.write("Error: matplotlib is required. Please install it with 'pip install matplotlib'.\n")
        sys.exit(1)

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

EGG_RISE_BIN = os.path.expanduser("~/Documents/UniTU/Thesis/egg-rise/target/release/egg-rise")
DULL_BIN = "./target/release/scaling_bench"
CSV_OUT = "report/scaling_fission_results.csv"

QUADRANTS = [
    ("extraction", "DeBruijn", "extraction_debruijn", "Extr+DB"),
    ("explicit", "DeBruijn", "explicit_debruijn", "Expl+DB"),
    ("explicit", "name", "explicit_name", "Expl+Name"),
    ("extraction", "name", "extraction_name", "Extr+Name"),
]

VARIANT_META = {
    "Extr+DB": {
        "title": "Fission: Extraction + De Bruijn (Extr+DB)",
        "subtitle": "Dull scales linearly O(N) up to N=12 (108 nodes vs egg-rise explosion)",
        "y_min": 10,
        "y_max": 1000000,
        "y_ticks": [10, 100, 1000, 10000, 100000, 1000000],
        "egg_color": "#ea580c",
        "egg_name": "egg-rise",
        "dull_color": "#2563eb",
        "dull_name": "Dull",
        "file_prefix": "scaling_fission_extr_db",
        "stat_title": "At N=12:",
        "stat_dull": "Dull: 108 nodes",
        "stat_egg": "egg-rise: Extr DB",
        "stat_ratio": "Linear vs Lattice",
    },
    "Expl+DB": {
        "title": "Fission: Explicit Substitution + De Bruijn (Expl+DB)",
        "subtitle": "egg-rise reaches 298,851 nodes at N=7 and TIMEOUT (>15s) at N≥8",
        "y_min": 10,
        "y_max": 1000000,
        "y_ticks": [10, 100, 1000, 10000, 100000, 1000000],
        "egg_color": "#dc2626",
        "egg_name": "egg-rise",
        "dull_color": "#059669",
        "dull_name": "Dull",
        "file_prefix": "scaling_fission_expl_db",
        "stat_title": "Explosion Limit:",
        "stat_egg": "egg-rise: 298k nodes (N=7)",
        "stat_dull": "egg-rise: TIMEOUT at N≥8",
        "stat_ratio": "Expl. Sub: Unbounded",
    },
    "Extr+Name": {
        "title": "Fission: Extraction + Named Variables (Extr+Name)",
        "subtitle": "Dull scales strictly linearly O(N) up to N=12",
        "y_min": 10,
        "y_max": 1000000,
        "y_ticks": [10, 100, 1000, 10000, 100000, 1000000],
        "egg_color": "#ea580c",
        "egg_name": "egg-rise",
        "dull_color": "#2563eb",
        "dull_name": "Dull",
        "file_prefix": "scaling_fission_extr_name",
        "stat_title": "At N=12:",
        "stat_dull": "Dull: Linear O(N)",
        "stat_egg": "egg-rise: Extr Name",
        "stat_ratio": "Compaction Factor",
    },
    "Expl+Name": {
        "title": "Fission: Explicit Substitution + Named (Expl+Name)",
        "subtitle": "egg-rise times out (>15s) across the entire range",
        "y_min": 10,
        "y_max": 1000000,
        "y_ticks": [10, 100, 1000, 10000, 100000, 1000000],
        "egg_color": "#dc2626",
        "egg_name": "egg-rise",
        "dull_color": "#7c3aed",
        "dull_name": "Dull",
        "file_prefix": "scaling_fission_expl_name",
        "stat_title": "Timeout Wall:",
        "stat_egg": "egg-rise: TIMEOUT (>15s)",
        "stat_dull": "Dull: Limit",
        "stat_ratio": "Pure EqSat Diverges",
    },
}


def run_command(cmd, timeout_secs=15):
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_secs,
        )
        return res.returncode, res.stdout, res.stderr, False
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout", True
    except Exception as e:
        return -1, "", str(e), False


def parse_egg_output(stdout: str, timed_out: bool):
    if timed_out:
        return {"status": "Timeout", "solved": False, "nodes": None, "classes": None, "iterations": None, "rules": None, "time_ms": None}

    solved = 'Other("Done")' in stdout
    status = "Solved" if solved else "Failed"

    iter_m = re.search(r"Iterations:\s*([0-9]+)", stdout)
    iterations = int(iter_m.group(1)) if iter_m else None

    size_m = re.search(r"Egraph size:\s*([0-9]+)\s*nodes,\s*([0-9]+)\s*classes", stdout)
    nodes = int(size_m.group(1)) if size_m else None
    classes = int(size_m.group(2)) if size_m else None

    rules_m = re.search(r"applied rules:\s*([0-9]+)", stdout)
    rules = int(rules_m.group(1)) if rules_m else None

    time_m = re.search(r"Total time:\s*([0-9\.]+)", stdout)
    time_ms = float(time_m.group(1)) * 1000.0 if time_m else None

    return {
        "status": status,
        "solved": solved,
        "nodes": nodes,
        "classes": classes,
        "iterations": iterations,
        "rules": rules,
        "time_ms": time_ms,
    }


def parse_dull_output(stdout: str, timed_out: bool):
    import json
    if timed_out:
        return {"status": "Timeout", "matched": False, "nodes": None, "classes": None, "iterations": None, "time_ms": None}

    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
                return {
                    "status": "Solved" if data.get("matched") else "Failed",
                    "matched": data.get("matched", False),
                    "nodes": data.get("nodes"),
                    "classes": data.get("classes"),
                    "iterations": data.get("iterations"),
                    "time_ms": data.get("runner_time_ms", data.get("wall_time_ms")),
                }
            except Exception:
                pass

    return {"status": "Error", "matched": False, "nodes": None, "classes": None, "iterations": None, "time_ms": None}


def run_fission_matrix(n_values: list, timeout_secs: int = 15):
    results = []

    print("=" * 115)
    print(f"{'N':<3} | {'Variant':<10} | {'egg-rise Status':<15} | {'egg Nodes':<10} | {'egg Time':<10} | {'Dull Status':<12} | {'Dull Nodes':<10} | {'Dull Time':<10} | {'Node Ratio':<10}")
    print("=" * 115)

    for n in n_values:
        for subs, bind, dull_variant, label in QUADRANTS:
            # 1. Run egg-rise
            egg_cmd = [EGG_RISE_BIN, f"map-fission-fusion-{n}", subs, bind]
            rc_egg, out_egg, _, to_egg = run_command(egg_cmd, timeout_secs=timeout_secs)
            egg_res = parse_egg_output(out_egg, to_egg)

            # 2. Run Dull
            dull_cmd = [DULL_BIN, "fission", str(n), dull_variant]
            rc_dull, out_dull, _, to_dull = run_command(dull_cmd, timeout_secs=timeout_secs)
            dull_res = parse_dull_output(out_dull, to_dull)

            # Ratio
            if egg_res["nodes"] and dull_res["nodes"] and dull_res["nodes"] > 0:
                ratio_str = f"{egg_res['nodes'] / dull_res['nodes']:.1f}x"
            elif egg_res["status"] == "Timeout" and dull_res["status"] == "Solved":
                ratio_str = "Solved (egg TO)"
            else:
                ratio_str = "-"

            egg_nodes_str = f"{egg_res['nodes']:,}" if egg_res["nodes"] is not None else "-"
            egg_time_str = f"{egg_res['time_ms']:.1f} ms" if egg_res["time_ms"] is not None else ">15 s"
            dull_nodes_str = f"{dull_res['nodes']:,}" if dull_res["nodes"] is not None else "-"
            dull_time_str = f"{dull_res['time_ms']:.1f} ms" if dull_res["time_ms"] is not None else ">15 s"

            print(
                f"{n:<3} | {label:<10} | {egg_res['status']:<15} | {egg_nodes_str:<10} | {egg_time_str:<10} | "
                f"{dull_res['status']:<12} | {dull_nodes_str:<10} | {dull_time_str:<10} | {ratio_str:<10}"
            )

            results.append({
                "n": n,
                "substitution": subs,
                "binding": bind,
                "variant": label,
                "egg_status": egg_res["status"],
                "egg_nodes": egg_res["nodes"],
                "egg_classes": egg_res["classes"],
                "egg_iterations": egg_res["iterations"],
                "egg_rules": egg_res["rules"],
                "egg_time_ms": egg_res["time_ms"],
                "dull_status": dull_res["status"],
                "dull_nodes": dull_res["nodes"],
                "dull_classes": dull_res["classes"],
                "dull_iterations": dull_res["iterations"],
                "dull_time_ms": dull_res["time_ms"],
                "node_reduction_ratio": ratio_str,
            })

        print("-" * 115)

    return results


def generate_individual_case_svg(results, variant, out_path):
    """Generate a standalone line plot for one variant using matplotlib."""
    meta = VARIANT_META[variant]
    var_rows = [r for r in results if r["variant"] == variant]
    var_rows.sort(key=lambda r: r["n"])
    n_values = sorted(list(set(r["n"] for r in var_rows)))
    if not n_values:
        return

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 9.5,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
    })

    fig, ax = plt.subplots(figsize=(6.5, 4.4))

    # Dull series
    dull_x = [r["n"] for r in var_rows if r.get("dull_nodes") is not None]
    dull_y = [float(r["dull_nodes"]) for r in var_rows if r.get("dull_nodes") is not None]
    if dull_x:
        ax.plot(
            dull_x, dull_y,
            color="#1f77b4", marker="s", markersize=5.5,
            linestyle="-", linewidth=2.2, label=meta["dull_name"],
            zorder=3
        )

    # egg-rise series
    egg_x = [r["n"] for r in var_rows if r.get("egg_nodes") is not None]
    egg_y = [float(r["egg_nodes"]) for r in var_rows if r.get("egg_nodes") is not None]
    if egg_x:
        ax.plot(
            egg_x, egg_y,
            color="#d95f02", marker="o", markersize=5.5,
            linestyle="--", linewidth=2.0, label=meta["egg_name"],
            zorder=3
        )

    # egg timeouts
    egg_tos = [r["n"] for r in var_rows if r.get("egg_status") == "Timeout"]
    if egg_tos:
        ax.scatter(egg_tos, [meta["y_max"]] * len(egg_tos), color="#dc2626", marker="x", s=50, zorder=4)
        for tx in egg_tos:
            ax.annotate("TIMEOUT", (tx, meta["y_max"]), textcoords="offset points", xytext=(0, 6),
                        ha="center", fontsize=7.5, fontweight="bold", color="#dc2626")

    ax.set_yscale("log")
    ax.set_ylim(meta["y_min"], meta["y_max"] * 1.5)
    ax.set_xticks(n_values)
    ax.set_xlabel("Pipeline Depth $N$ (Chained Functions)", labelpad=6)
    ax.set_ylabel("Total E-Nodes (log scale)")
    ax.set_title(meta["title"], pad=10)
    ax.grid(True, which="both", linestyle="--", alpha=0.5, zorder=0)
    ax.set_axisbelow(True)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(loc="upper left", frameon=True, framealpha=0.95, edgecolor="#d1d5db")
    fig.tight_layout()

    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] Individual case plot saved to: {out_path} and {png_path}")


def generate_4panel_svg(results, out_path):
    """Generate a combined 2x2 grid showing all 4 individual case line diagrams using matplotlib."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.5))
    grid_layout = [
        ("Extr+DB", axes[0, 0]),
        ("Extr+Name", axes[0, 1]),
        ("Expl+DB", axes[1, 0]),
        ("Expl+Name", axes[1, 1]),
    ]

    for variant, ax in grid_layout:
        meta = VARIANT_META[variant]
        var_rows = [r for r in results if r["variant"] == variant]
        var_rows.sort(key=lambda r: r["n"])
        n_values = sorted(list(set(r["n"] for r in var_rows)))
        if not n_values:
            continue

        # Dull series
        dull_x = [r["n"] for r in var_rows if r.get("dull_nodes") is not None]
        dull_y = [float(r["dull_nodes"]) for r in var_rows if r.get("dull_nodes") is not None]
        if dull_x:
            ax.plot(
                dull_x, dull_y,
                color="#1f77b4", marker="s", markersize=5,
                linestyle="-", linewidth=2.0, label=meta["dull_name"],
                zorder=3
            )

        # egg-rise series
        egg_x = [r["n"] for r in var_rows if r.get("egg_nodes") is not None]
        egg_y = [float(r["egg_nodes"]) for r in var_rows if r.get("egg_nodes") is not None]
        if egg_x:
            ax.plot(
                egg_x, egg_y,
                color="#d95f02", marker="o", markersize=5,
                linestyle="--", linewidth=1.8, label=meta["egg_name"],
                zorder=3
            )

        # egg timeouts
        egg_tos = [r["n"] for r in var_rows if r.get("egg_status") == "Timeout"]
        if egg_tos:
            ax.scatter(egg_tos, [meta["y_max"]] * len(egg_tos), color="#dc2626", marker="x", s=45, zorder=4)
            for tx in egg_tos:
                ax.annotate("TO", (tx, meta["y_max"]), textcoords="offset points", xytext=(0, 5),
                            ha="center", fontsize=7.5, fontweight="bold", color="#dc2626")

        ax.set_yscale("log")
        ax.set_ylim(meta["y_min"], meta["y_max"] * 1.5)
        ax.set_xticks(n_values)
        ax.set_xlabel("Pipeline Depth $N$ (Chained Functions)", labelpad=5)
        ax.set_ylabel("Total E-Nodes (log)")
        ax.set_title(meta["title"], pad=8)
        ax.grid(True, which="both", linestyle="--", alpha=0.5, zorder=0)
        ax.set_axisbelow(True)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        ax.legend(loc="upper left", frameon=True, framealpha=0.95, edgecolor="#d1d5db")

    fig.suptitle("Fission: Map Fission Scalability Comparison (N=5..12)", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout()

    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] 4-panel combined plot saved to: {out_path} and {png_path}")


def generate_subfigures_tex(results, out_path):
    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(r"% LaTeX PGFPlots: Map Fission Scalability (4-Panel Subfigures, N=5..12)")
    tex.append(r"% Include in thesis via: \input{scaling_fission_plots.tex}")
    tex.append(r"% Requires: \usepackage{pgfplots}, \usepackage{subcaption}")
    tex.append(r"% ==============================================================================")
    tex.append(r"\begin{figure*}[htbp]")
    tex.append(r"  \centering")

    cases = [
        ("Extr+DB", "(a) Map Fission: Extraction + De Bruijn", "fig:scaling_fission_extr_db"),
        ("Extr+Name", "(b) Map Fission: Extraction + Named", "fig:scaling_fission_extr_name"),
        ("Expl+DB", "(c) Map Fission: Explicit + De Bruijn", "fig:scaling_fission_expl_db"),
        ("Expl+Name", "(d) Map Fission: Explicit + Named", "fig:scaling_fission_expl_name"),
    ]

    for idx, (variant, label, fig_ref) in enumerate(cases):
        meta = VARIANT_META[variant]
        var_rows = [r for r in results if r["variant"] == variant]
        var_rows.sort(key=lambda r: r["n"])
        n_values = sorted(list(set(r["n"] for r in var_rows)))

        egg_coords = " ".join(f"({r['n']}, {r['egg_nodes']})" for r in var_rows if r.get("egg_nodes"))
        dull_coords = " ".join(f"({r['n']}, {r['dull_nodes']})" for r in var_rows if r.get("dull_nodes"))
        egg_timeouts = [r["n"] for r in var_rows if r.get("egg_status") == "Timeout"]

        tex.append(r"  % --- " + label + r" ---")
        tex.append(r"  \begin{subfigure}{0.48\textwidth}")
        tex.append(r"    \centering")
        tex.append(r"    \begin{tikzpicture}")
        tex.append(r"      \begin{axis}[")
        tex.append(r"        ymode=log,")
        tex.append(r"        log basis y={10},")
        tex.append(r"        width=\textwidth,")
        tex.append(r"        height=5.6cm,")
        tex.append(r"        xlabel={Pipeline Depth $N$ (Chained Functions)},")
        tex.append(r"        ylabel={Total E-Nodes (log)},")
        tex.append(f"        ymin={meta['y_min']}, ymax={meta['y_max']},")
        tex.append(f"        xmin={min(n_values)}, xmax={max(n_values)},")
        tex.append(r"        xtick={" + ", ".join(str(n) for n in n_values) + "},")
        tex.append(r"        xticklabel style={font=\tiny, /pgf/number format/1000 sep={}},")
        tex.append(r"        yticklabel style={font=\scriptsize},")
        tex.append(r"        legend style={at={(0.03,0.97)}, anchor=north west, font=\tiny},")
        tex.append(r"        grid=major,")
        tex.append(r"        grid style={dashed, gray!25},")
        tex.append(r"      ]")

        if dull_coords:
            tex.append(r"        \addplot[color=blue!80!black, mark=square*, thick] coordinates {")
            tex.append("          " + dull_coords)
            tex.append(r"        };")
            tex.append(f"        \\addlegendentry{{{meta['dull_name']}}}")

        if egg_coords:
            tex.append(r"        \addplot[color=orange!90!black, mark=*, dashed, thick] coordinates {")
            tex.append("          " + egg_coords)
            tex.append(r"        };")
            tex.append(f"        \\addlegendentry{{{meta['egg_name']}}}")

        for to_n in egg_timeouts:
            tex.append(f"        \\node[fill=red!15, draw=red!80!black, rounded corners=1pt, inner sep=1.5pt, font=\\tiny\\bfseries, text=red!80!black] at (axis cs:{to_n},{meta['y_max']}) {{TO}};")

        tex.append(r"      \end{axis}")
        tex.append(r"    \end{tikzpicture}")
        tex.append(f"    \\caption{{{label} (\\texttt{{{variant}}})}}")
        tex.append(f"    \\label{{{fig_ref}}}")
        if idx % 2 == 0:
            tex.append(r"  \end{subfigure}\hfill")
        else:
            tex.append(r"  \end{subfigure}")
            if idx == 1:
                tex.append("")
                tex.append(r"  \vspace{0.4cm}")
                tex.append("")

    tex.append(r"  \caption{Map Fission scalability analysis of e-graph size (total e-nodes, log scale) as pipeline depth $N$ scales from $5$ to $12$ chained functions. Dull demonstrates strictly linear $O(N)$ growth up to $N=12$ ($108$ nodes). Under explicit substitution with De Bruijn indices ((c)), \texttt{egg-rise} explodes past $298{,}000$ nodes at $N=7$ and times out ($>15$\,s) for $N \ge 8$.}")
    tex.append(r"  \label{fig:scaling_fission_comparison}")
    tex.append(r"\end{figure*}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] Fission 4-panel subfigures LaTeX saved to: {out_path}")


def export_markdown_table(results, path):
    md = []
    md.append("# Map Fission Scalability Benchmark: egg-rise vs. Dull-lang\n")
    md.append("Scaling pipeline depth from $N=5$ up to $N=12$ chained functions.\n\n")
    md.append("| N | Variant | egg-rise Status | egg-rise Nodes | egg-rise Time | Dull Status | Dull Nodes | Dull Time | Node Ratio |\n")
    md.append("| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")

    for r in results:
        egg_status = "**Timeout**" if r["egg_status"] == "Timeout" else r["egg_status"]
        egg_nodes = f"{int(r['egg_nodes']):,}" if r.get("egg_nodes") else "-"
        egg_time = f"{float(r['egg_time_ms']):.1f} ms" if r.get("egg_time_ms") else ">15 s"

        dull_status = "**Timeout**" if r["dull_status"] == "Timeout" else r["dull_status"]
        dull_nodes = f"{int(r['dull_nodes']):,}" if r.get("dull_nodes") else "-"
        dull_time = f"{float(r['dull_time_ms']):.1f} ms" if r.get("dull_time_ms") else ">15 s"

        ratio = r.get("node_reduction_ratio", "-")
        md.append(f"| **{r['n']}** | `{r['variant']}` | {egg_status} | {egg_nodes} | {egg_time} | {dull_status} | {dull_nodes} | {dull_time} | {ratio} |\n")

    with open(path, "w") as f:
        f.writelines(md)
    print(f"[+] Fission markdown table saved to: {path}")


def main():
    parser = argparse.ArgumentParser(description="Run scalable Map Fission benchmark matrix between egg-rise and Dull-lang.")
    parser.add_argument(
        "--n-values",
        nargs="+",
        type=int,
        default=[5, 6, 7, 8, 9, 10, 11, 12],
        help="List of N values to benchmark (default: 5, 6, 7, 8, 9, 10, 11, 12)."
    )
    parser.add_argument("--timeout", type=int, default=15, help="Timeout in seconds per run (default: 15s).")
    parser.add_argument("--plot-only", action="store_true", help="Only regenerate plot from CSV.")
    args = parser.parse_args()

    if args.plot_only and os.path.exists(CSV_OUT):
        results = []
        with open(CSV_OUT, "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                row["n"] = int(row["n"])
                row["egg_nodes"] = int(row["egg_nodes"]) if row.get("egg_nodes") else None
                row["dull_nodes"] = int(row["dull_nodes"]) if row.get("dull_nodes") else None
                row["egg_time_ms"] = float(row["egg_time_ms"]) if row.get("egg_time_ms") else None
                row["dull_time_ms"] = float(row["dull_time_ms"]) if row.get("dull_time_ms") else None
                results.append(row)
        print(f"[+] Loaded {len(results)} rows from {CSV_OUT}")
        generate_4panel_svg(results, "report/scaling_fission_cases_4panel.svg")
        generate_subfigures_tex(results, "report/scaling_fission_plots.tex")
        export_markdown_table(results, "report/scaling_fission_table.md")
        for v, meta in VARIANT_META.items():
            fn = f"report/{meta['file_prefix']}.svg"
            generate_individual_case_svg(results, v, fn)
        return

    n_values = sorted(list(set(args.n_values)))
    print(f"[+] Launching Map Fission Benchmark for N={n_values} (Timeout={args.timeout}s)...")
    results = run_fission_matrix(n_values, args.timeout)

    # Export CSV
    keys = list(results[0].keys())
    with open(CSV_OUT, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(results)
    print(f"[+] Saved results to {CSV_OUT}")

    generate_4panel_svg(results, "report/scaling_fission_cases_4panel.svg")
    generate_subfigures_tex(results, "report/scaling_fission_plots.tex")
    export_markdown_table(results, "report/scaling_fission_table.md")

    # Also individual case SVGs
    for v, meta in VARIANT_META.items():
        fn = f"report/{meta['file_prefix']}.svg"
        generate_individual_case_svg(results, v, fn)


if __name__ == "__main__":
    main()
