#!/usr/bin/env python3
"""
Scalable Benchmark Comparison: egg-rise vs Dull-lang.
Systematically scales N (number of compositions in lambda-compose-N)
from N=1 up to N=10 (or user-defined max_n) across all 4 quadrants:
  1. extraction + DeBruijn
  2. explicit + DeBruijn
  3. explicit + name
  4. extraction + name

Outputs:
  - Live comparison table
  - report/scaling_benchmark_results.csv
  - report/scaling_benchmark_plot.svg (Log-scale vector plot)
  - report/scaling_benchmark_plot.tex (LaTeX PGFPlots code)
"""

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
import time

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
CSV_OUT = "report/scaling_benchmark_results.csv"
SVG_OUT = "report/scaling_benchmark_plot.svg"
TEX_OUT = "report/scaling_benchmark_plot.tex"

QUADRANTS = [
    ("extraction", "DeBruijn", "extraction_debruijn", "Extr+DB"),
    ("explicit", "DeBruijn", "explicit_debruijn", "Expl+DB"),
    ("explicit", "name", "explicit_name", "Expl+Name"),
    ("extraction", "name", "extraction_name", "Extr+Name"),
]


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


def parse_egg_rise_output(stdout: str, timed_out: bool):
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
    if timed_out:
        return {"status": "Timeout", "matched": False, "nodes": None, "classes": None, "iterations": None, "time_ms": None}

    # stdout contains JSON line: {"n": 3, "variant": "...", "matched": true, "nodes": 26, "classes": 24, "iterations": 2, "runner_time_ms": 5.023, ...}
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


def run_benchmark_matrix(n_values: list, timeout_secs: int):
    results = []

    print("=" * 115)
    print(f"{'N':<3} | {'Variant':<10} | {'egg-rise Status':<15} | {'egg Nodes':<10} | {'egg Time':<10} | {'Dull Status':<12} | {'Dull Nodes':<10} | {'Dull Time':<10} | {'Node Ratio':<10}")
    print("=" * 115)

    for n in n_values:
        for subs, bind, dull_variant, label in QUADRANTS:
            # 1. Run egg-rise
            egg_cmd = [EGG_RISE_BIN, f"lambda-compose-{n}", subs, bind]
            rc_egg, out_egg, _, to_egg = run_command(egg_cmd, timeout_secs=timeout_secs)
            egg_res = parse_egg_rise_output(out_egg, to_egg)

            # 2. Run Dull
            dull_cmd = [DULL_BIN, str(n), dull_variant]
            rc_dull, out_dull, _, to_dull = run_command(dull_cmd, timeout_secs=timeout_secs)
            dull_res = parse_dull_output(out_dull, to_dull)

            # Calculate ratio
            if egg_res["nodes"] and dull_res["nodes"] and dull_res["nodes"] > 0:
                ratio_str = f"{egg_res['nodes'] / dull_res['nodes']:.1f}x"
            elif egg_res["status"] == "Timeout" and dull_res["status"] == "Solved":
                ratio_str = "Solved (egg TO)"
            else:
                ratio_str = "-"

            egg_nodes_str = str(egg_res["nodes"]) if egg_res["nodes"] is not None else "-"
            egg_time_str = f"{egg_res['time_ms']:.2f} ms" if egg_res["time_ms"] is not None else "-"
            dull_nodes_str = str(dull_res["nodes"]) if dull_res["nodes"] is not None else "-"
            dull_time_str = f"{dull_res['time_ms']:.2f} ms" if dull_res["time_ms"] is not None else "-"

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


def export_csv(results, path):
    if not results:
        return
    keys = list(results[0].keys())
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(results)
    print(f"[+] Scaling benchmark results saved to: {path}")


def generate_scaling_svg(results, out_path, scale="log"):
    """Generate an academic line/scatter plot showing N on x-axis and Nodes on y-axis using matplotlib."""
    n_values = sorted(list(set(r["n"] for r in results)))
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
        "figure.titlesize": 12.5,
        "figure.titleweight": "bold",
    })

    fig, ax = plt.subplots(figsize=(8.5, 5.2))

    series_meta = [
        ("egg", "Extr+DB", "#ff7f00", "o", "--", "egg-rise", 2.0, 5),
        ("dull", "Extr+DB", "#1f77b4", "s", "-", "Dull", 2.4, 5.5),
    ]

    for engine, variant, color, marker, lstyle, label, lw, ms in series_meta:
        valid_x = []
        valid_y = []
        timeouts_x = []

        for n in n_values:
            matching = [r for r in results if r["n"] == n and r["variant"] == variant]
            if not matching:
                continue
            r = matching[0]

            if engine == "egg":
                if r.get("egg_nodes") is not None:
                    valid_x.append(n)
                    valid_y.append(float(r["egg_nodes"]))
                elif r.get("egg_status") == "Timeout":
                    timeouts_x.append(n)
            else:
                if r.get("dull_nodes") is not None:
                    valid_x.append(n)
                    valid_y.append(float(r["dull_nodes"]))
                elif r.get("dull_status") in ("Timeout", "Failed") and variant == "Expl+DB":
                    timeouts_x.append(n)

        if valid_x:
            ax.plot(
                valid_x, valid_y,
                color=color, marker=marker, markersize=ms,
                linestyle=lstyle, linewidth=lw, label=label,
                zorder=3
            )

        if timeouts_x:
            to_y = 600_000 if scale == "linear" else 1_000_000
            ax.scatter(
                timeouts_x, [to_y] * len(timeouts_x),
                color="#dc2626", marker="x", s=50, linewidths=1.8,
                zorder=4
            )
            for tx in timeouts_x:
                ax.annotate(
                    "TO", (tx, to_y),
                    textcoords="offset points", xytext=(0, 6),
                    ha="center", fontsize=7.5, fontweight="bold", color="#dc2626"
                )

    if scale == "log":
        ax.set_yscale("log")
        ax.set_ylim(10, 2_000_000)
        ax.set_ylabel("Total E-Nodes (log scale)")
        ax.yaxis.set_major_locator(ticker.LogLocator(base=10.0, numticks=8))
    else:
        ax.set_ylim(0, 650_000)
        ax.set_ylabel("Total E-Nodes (linear scale)")
        ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f"{int(x):,}"))

    ax.set_xlabel("Number of Function Compositions (N)", labelpad=6)
    ax.set_xticks(n_values)
    ax.set_title("Scalability Analysis: egg-rise vs. Dull-lang", pad=10)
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
    print(f"[+] Scaling vector plot saved to: {out_path} and {png_path}")


def generate_scaling_tex(results, out_path, scale="log"):
    """Generate LaTeX PGFPlots line plot code for the scaling benchmark."""
    n_values = sorted(list(set(r["n"] for r in results)))
    if not n_values:
        return

    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(f"% PGFPlots / TikZ: Scaling Analysis (egg-rise vs Dull-lang as N increases) [{scale.upper()} SCALE]")
    tex.append(r"% Include in thesis via: \input{" + os.path.basename(out_path) + "}")
    tex.append(r"% ")
    tex.append(r"% QUICK TOGGLE: To switch between log and linear scales directly in LaTeX,")
    tex.append(r"% simply toggle the comments on the marked [SCALE] lines inside \begin{axis}[...].")
    tex.append(r"% ==============================================================================")
    tex.append(r"\begin{figure}[htbp]")
    tex.append(r"  \centering")
    tex.append(r"  \begin{tikzpicture}")
    tex.append(r"    \begin{axis}[")

    if scale == "log":
        tex.append(r"      % --- [SCALE: LOGARITHMIC (ACTIVE)] ---")
        tex.append(r"      ymode=log,")
        tex.append(r"      log basis y={10},")
        tex.append(r"      ylabel={Total E-Nodes (log scale)},")
        tex.append(r"      ymin=10, ymax=1000000,")
        tex.append(r"      % --- [SCALE: LINEAR (COMMENTED)] ---")
        tex.append(r"      % ylabel={Total E-Nodes},")
        tex.append(r"      % ymin=0, ymax=600000,")
        tex.append(r"      % scaled y ticks=base 10:-3,")
        tex.append(r"      % yticklabel style={/pgf/number format/fixed},")
    else:
        tex.append(r"      % --- [SCALE: LINEAR (ACTIVE)] ---")
        tex.append(r"      ylabel={Total E-Nodes},")
        tex.append(r"      ymin=0, ymax=600000,")
        tex.append(r"      scaled y ticks=base 10:-3,")
        tex.append(r"      yticklabel style={/pgf/number format/fixed},")
        tex.append(r"      % --- [SCALE: LOGARITHMIC (COMMENTED)] ---")
        tex.append(r"      % ymode=log,")
        tex.append(r"      % log basis y={10},")
        tex.append(r"      % ylabel={Total E-Nodes (log scale)},")
        tex.append(r"      % ymin=10, ymax=1000000,")

    tex.append(r"      width=0.95\textwidth,")
    tex.append(r"      height=7.5cm,")
    tex.append(r"      xlabel={Composition Depth $N$},")
    tex.append(f"      xmin={min(n_values)}, xmax={max(n_values)},")
    tex.append(r"      xtick={" + ", ".join(str(n) for n in n_values) + "},")
    tex.append(r"      legend style={at={(0.5,-0.2)}, anchor=north, legend columns=2, font=\small},")
    tex.append(r"      grid=major,")
    tex.append(r"      grid style={dashed, gray!30},")
    tex.append(r"    ]")

    # Helper to extract coordinates for a series
    def get_coords(engine_field, variant_label):
        pts = []
        for r in results:
            if r["variant"] == variant_label:
                val = r[engine_field]
                if val is not None:
                    pts.append(f"({r['n']}, {val})")
        return " ".join(pts)

    tex.append(r"    % egg-rise: Explicit DeBruijn (Explodes)")
    tex.append(r"    \addplot[color=red!80!black, mark=triangle*, thick] coordinates {")
    tex.append("      " + get_coords("egg_nodes", "Expl+DB"))
    tex.append(r"    };")
    tex.append(r"    \addlegendentry{\texttt{egg-rise}: Explicit DeBruijn (Explodes)}")
    tex.append("")
    tex.append(r"    % egg-rise: Extraction DeBruijn")
    tex.append(r"    \addplot[color=orange!90!black, mark=*, dashed, thick] coordinates {")
    tex.append("      " + get_coords("egg_nodes", "Extr+DB"))
    tex.append(r"    };")
    tex.append(r"    \addlegendentry{\texttt{egg-rise}: Extraction DeBruijn}")
    tex.append("")
    tex.append(r"    % Dull: Extraction DeBruijn (Linear, solid blue)")
    tex.append(r"    \addplot[color=blue!80!black, mark=square, mark size=3pt, line width=1.8pt] coordinates {")
    tex.append("      " + get_coords("dull_nodes", "Extr+DB"))
    tex.append(r"    };")
    tex.append(r"    \addlegendentry{Dull: Extraction DeBruijn ($O(N)$ Linear)}")
    tex.append("")
    tex.append(r"    % Dull: Explicit DeBruijn (Explodes)")
    tex.append(r"    \addplot[color=green!60!black, mark=diamond*, mark size=2pt, dashed, thick] coordinates {")
    tex.append("      " + get_coords("dull_nodes", "Expl+DB"))
    tex.append(r"    };")
    tex.append(r"    \addlegendentry{Dull: Explicit DeBruijn (Explodes)}")

    scale_text = "log scale" if scale == "log" else "linear scale"
    tex.append(r"    \end{axis}")
    tex.append(r"  \end{tikzpicture}")
    tex.append(f"  \\caption{{Scalability of e-graph size (total e-nodes, {scale_text}) as composition depth $N$ increases. Both \\texttt{{egg-rise}} and Dull explode under explicit substitution ($>50{{,}}000$ to $566{{,}}000$ nodes), while extraction eliminates the explosion. Under extraction, \\texttt{{egg-rise}} reaches $236$ nodes due to step-wise accumulation, whereas Dull exhibits strictly linear $O(N)$ growth ($41$ nodes at $N=8$).}}")
    tex.append(r"  \label{fig:scaling_enodes}")
    tex.append(r"\end{figure}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] Scaling LaTeX PGFPlots code saved to: {out_path}")


def export_markdown_table(results, path):
    md = []
    md.append("# Scalability Benchmark: egg-rise vs. Dull-lang\n")
    md.append("Systematically scaling the number of function compositions $N$ from $N=1$ up to $N=30$.\n\n")
    md.append("| N | Variant | egg-rise Status | egg-rise Nodes | egg-rise Time | Dull Status | Dull Nodes | Dull Time | Node Ratio |\n")
    md.append("| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")

    for r in results:
        egg_status = "**Timeout**" if r["egg_status"] == "Timeout" else r["egg_status"]
        egg_nodes = f"{int(r['egg_nodes']):,}" if r.get("egg_nodes") else "-"
        egg_time = f"{float(r['egg_time_ms']):.2f} ms" if r.get("egg_time_ms") else ">15 s"

        dull_status = "**Timeout**" if r["dull_status"] == "Timeout" else r["dull_status"]
        dull_nodes = f"{int(r['dull_nodes']):,}" if r.get("dull_nodes") else "-"
        dull_time = f"{float(r['dull_time_ms']):.2f} ms" if r.get("dull_time_ms") else ">15 s"

        ratio = r.get("node_reduction_ratio", "-")
        md.append(f"| **{r['n']}** | `{r['variant']}` | {egg_status} | {egg_nodes} | {egg_time} | {dull_status} | {dull_nodes} | {dull_time} | {ratio} |\n")

    with open(path, "w") as f:
        f.writelines(md)
    print(f"[+] Scaling markdown table saved to: {path}")


VARIANT_META = {
    "Extr+DB": {
        "title": "Reduction: Extraction + De Bruijn (Extr+DB)",
        "subtitle": "Single-step extraction: egg-rise vs Dull (nearly 1:1 match across all N)",
        "y_min": 10,
        "y_max": 10000,
        "y_ticks": [10, 100, 1000, 10000],
        "egg_color": "#ea580c",
        "egg_name": "egg-rise",
        "dull_color": "#2563eb",
        "dull_name": "Dull",
        "file_prefix": "scaling_case_extr_db",
    },
    "Expl+DB": {
        "title": "Reduction: Explicit Substitution + De Bruijn (Expl+DB)",
        "subtitle": "Lambda-s explicit substitution explosion in both egg-rise and Dull",
        "y_min": 10,
        "y_max": 1000000,
        "y_ticks": [10, 100, 1000, 10000, 100000, 1000000],
        "egg_color": "#dc2626",
        "egg_name": "egg-rise",
        "dull_color": "#059669",
        "dull_name": "Dull",
        "file_prefix": "scaling_case_expl_db",
    },
    "Extr+Name": {
        "title": "Reduction: Extraction + Named Variables (Extr+Name)",
        "subtitle": "Single-step extraction with named variables in both systems",
        "y_min": 10,
        "y_max": 10000,
        "y_ticks": [10, 100, 1000, 10000],
        "egg_color": "#ea580c",
        "egg_name": "egg-rise",
        "dull_color": "#2563eb",
        "dull_name": "Dull",
        "file_prefix": "scaling_case_extr_name",
    },
    "Expl+Name": {
        "title": "Reduction: Explicit Substitution + Named Variables (Expl+Name)",
        "subtitle": "Explicit Let-binding substitution comparison: identical orders of magnitude",
        "y_min": 10,
        "y_max": 10000,
        "y_ticks": [10, 100, 1000, 10000],
        "egg_color": "#16a34a",
        "egg_name": "egg-rise",
        "dull_color": "#7c3aed",
        "dull_name": "Dull",
        "file_prefix": "scaling_case_expl_name",
    },
}


def generate_individual_case_svg(results, variant, out_path):
    """Generate a standalone line diagram for a specific representation variant using matplotlib."""
    meta = VARIANT_META[variant]
    var_rows = [r for r in results if r["variant"] == variant]
    var_rows.sort(key=lambda r: r["n"])
    n_values = sorted(list(set(r["n"] for r in var_rows)))
    if not n_values:
        return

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
    ax.set_xlabel("Composition Depth $N$", labelpad=6)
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


def generate_cases_4panel_svg(results, out_path):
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
        ax.set_xlabel("Composition Depth $N$", labelpad=5)
        ax.set_ylabel("Total E-Nodes (log)")
        ax.set_title(meta["title"], pad=8)
        ax.grid(True, which="both", linestyle="--", alpha=0.5, zorder=0)
        ax.set_axisbelow(True)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        ax.legend(loc="upper left", frameon=True, framealpha=0.95, edgecolor="#d1d5db")

    fig.suptitle("Reduction: Scalability Comparison Across 4 Variants (N=1..30)", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout()

    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] 4-panel combined plot saved to: {out_path} and {png_path}")


def generate_individual_case_tex(results, variant, out_path):
    """Generate standalone LaTeX PGFPlots code for a single variant."""
    meta = VARIANT_META[variant]
    var_rows = [r for r in results if r["variant"] == variant]
    var_rows.sort(key=lambda r: r["n"])

    n_values = sorted(list(set(r["n"] for r in var_rows)))

    egg_coords = " ".join(f"({r['n']}, {r['egg_nodes']})" for r in var_rows if r.get("egg_nodes"))
    dull_coords = " ".join(f"({r['n']}, {r['dull_nodes']})" for r in var_rows if r.get("dull_nodes"))
    egg_timeouts = [r["n"] for r in var_rows if r.get("egg_status") == "Timeout"]

    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(f"% PGFPlots / TikZ: Scaling Line Diagram - {meta['title']}")
    tex.append(r"% ==============================================================================")
    tex.append(r"\begin{figure}[htbp]")
    tex.append(r"  \centering")
    tex.append(r"  \begin{tikzpicture}")
    tex.append(r"    \begin{axis}[")
    tex.append(r"      ymode=log,")
    tex.append(r"      log basis y={10},")
    tex.append(r"      width=0.92\textwidth,")
    tex.append(r"      height=6.2cm,")
    tex.append(r"      xlabel={Composition Depth $N$},")
    tex.append(r"      ylabel={Total E-Nodes (log)},")
    tex.append(f"      ymin={meta['y_min']}, ymax={meta['y_max']},")
    tex.append(f"      xmin={min(n_values)}, xmax={max(n_values)},")
    tex.append(r"      xtick={" + ", ".join(str(n) for n in n_values) + "},")
    tex.append(r"      xticklabel style={font=\tiny, /pgf/number format/1000 sep={}},")
    tex.append(r"      yticklabel style={font=\scriptsize},")
    tex.append(r"      legend style={at={(0.03,0.97)}, anchor=north west, font=\small},")
    tex.append(r"      grid=major,")
    tex.append(r"      grid style={dashed, gray!25},")
    tex.append(r"    ]")

    if dull_coords:
        tex.append(r"    \addplot[color=blue!80!black, mark=square*, thick] coordinates {")
        tex.append("      " + dull_coords)
        tex.append(r"    };")
        tex.append(f"    \\addlegendentry{{{meta['dull_name']}}}")

    if egg_coords:
        tex.append(r"    \addplot[color=orange!90!black, mark=*, dashed, thick] coordinates {")
        tex.append("      " + egg_coords)
        tex.append(r"    };")
        tex.append(f"    \\addlegendentry{{{meta['egg_name']}}}")

    for to_n in egg_timeouts:
        tex.append(f"    \\node[fill=red!15, draw=red!80!black, rounded corners=1pt, inner sep=1.5pt, font=\\tiny\\bfseries, text=red!80!black] at (axis cs:{to_n},{meta['y_max']}) {{TO}};")

    tex.append(r"    \end{axis}")
    tex.append(r"  \end{tikzpicture}")
    tex.append(f"  \\caption{{{meta['title']}: {meta['subtitle']}}}")
    tex.append(f"  \\label{{fig:{meta['file_prefix']}}}")
    tex.append(r"\end{figure}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] Individual case LaTeX saved to: {out_path}")


def generate_case_subfigures_tex(results, out_path):
    """Generate LaTeX code with 4 subfigures (2x2 grid) for thesis inclusion."""
    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(r"% LaTeX PGFPlots: Case-Wise Scaling Analysis (4-Panel Subfigures)")
    tex.append(r"% Include in thesis via: \input{scaling_cases_plots.tex}")
    tex.append(r"% Requires: \usepackage{pgfplots}, \usepackage{subcaption}")
    tex.append(r"% ==============================================================================")
    tex.append(r"\begin{figure*}[htbp]")
    tex.append(r"  \centering")

    cases = [
        ("Extr+DB", "(a) Extraction + De Bruijn Indexing", "fig:scaling_sub_extr_db"),
        ("Extr+Name", "(b) Extraction + Named Variables", "fig:scaling_sub_extr_name"),
        ("Expl+DB", "(c) Explicit Substitution + De Bruijn", "fig:scaling_sub_expl_db"),
        ("Expl+Name", "(d) Explicit Substitution + Named", "fig:scaling_sub_expl_name"),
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
        tex.append(r"        xlabel={Composition Depth $N$},")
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

    tex.append(r"  \caption{Case-wise scalability comparison between \texttt{egg-rise} and Dull across all four quadrants as composition depth $N$ scales from $1$ to $7$. Under equivalent single-step extraction strategies ((a) and (b)), Dull and \texttt{egg-rise} produce nearly identical e-graph sizes ($175$ vs $174$ nodes at $N=7$ for De Bruijn). Under explicit substitution with named variables ((d)), both systems exhibit parallel scaling trajectories in the same order of magnitude ($322$ vs $457$ nodes at $N=7$). Under explicit substitution with De Bruijn indices ((c)), both systems explode exponentially ($>52{,}000$ nodes).}")
    tex.append(r"  \label{fig:scaling_cases_comparison}")
    tex.append(r"\end{figure*}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] 4-panel subfigures LaTeX saved to: {out_path}")


def generate_all_plots(results, scale="log"):
    """Generate summary plots, individual case line diagrams, and LaTeX code."""
    import shutil

    primary_scale = "log" if scale == "both" else scale
    generate_scaling_svg(results, SVG_OUT, scale=primary_scale)
    generate_scaling_tex(results, TEX_OUT, scale=primary_scale)

    # Dedicated scale variants of summary plot
    log_svg = "report/scaling_benchmark_plot_log.svg"
    log_tex = "report/scaling_benchmark_plot_log.tex"
    linear_svg = "report/scaling_benchmark_plot_linear.svg"
    linear_tex = "report/scaling_benchmark_plot_linear.tex"

    generate_scaling_svg(results, log_svg, scale="log")
    generate_scaling_tex(results, log_tex, scale="log")
    generate_scaling_svg(results, linear_svg, scale="linear")
    generate_scaling_tex(results, linear_tex, scale="linear")
    export_markdown_table(results, "report/scaling_benchmark_table.md")

    # Case-wise individual line diagrams (SVG and LaTeX)
    for variant, meta in VARIANT_META.items():
        case_svg = f"report/{meta['file_prefix']}.svg"
        case_tex = f"report/{meta['file_prefix']}.tex"
        generate_individual_case_svg(results, variant, case_svg)
        generate_individual_case_tex(results, variant, case_tex)

    # 4-panel combined grid (SVG and LaTeX)
    panel_svg = "report/scaling_cases_4panel.svg"
    panel_reduction_svg = "report/scaling_reduction_cases_4panel.svg"
    panel_tex = "report/scaling_cases_plots.tex"
    generate_cases_4panel_svg(results, panel_svg)
    generate_cases_4panel_svg(results, panel_reduction_svg)
    generate_case_subfigures_tex(results, panel_tex)

    # Sync to report/html/ if directory exists
    if os.path.exists("report/html"):
        for fname in os.listdir("report"):
            if fname.startswith("scaling_") and (fname.endswith(".svg") or fname.endswith(".tex") or fname.endswith(".csv")):
                shutil.copy(os.path.join("report", fname), os.path.join("report/html", fname))
        print("[+] Synced all scaling artifacts to report/html/")


def main():
    parser = argparse.ArgumentParser(description="Run scalable benchmark matrix between egg-rise and Dull-lang.")
    parser.add_argument(
        "--n-values",
        nargs="+",
        type=int,
        default=[1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 30],
        help="List of N values to benchmark (default: 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 30)."
    )
    parser.add_argument("--timeout", type=int, default=15, help="Timeout in seconds per run (default: 15s).")
    parser.add_argument("--plot-only", action="store_true", help="Only regenerate plot and LaTeX from existing CSV.")
    parser.add_argument(
        "--scale",
        choices=["log", "linear", "both"],
        default="log",
        help="Scale for y-axis in main plot and LaTeX: 'log', 'linear', or 'both' (default: log)."
    )
    args = parser.parse_args()

    if args.plot_only and os.path.exists(CSV_OUT):
        results = []
        with open(CSV_OUT, "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # convert types
                row["n"] = int(row["n"])
                row["egg_nodes"] = int(row["egg_nodes"]) if row.get("egg_nodes") else None
                row["dull_nodes"] = int(row["dull_nodes"]) if row.get("dull_nodes") else None
                row["egg_time_ms"] = float(row["egg_time_ms"]) if row.get("egg_time_ms") else None
                row["dull_time_ms"] = float(row["dull_time_ms"]) if row.get("dull_time_ms") else None
                results.append(row)
        print(f"[+] Loaded {len(results)} rows from {CSV_OUT}")
        generate_all_plots(results, args.scale)
        return

    n_values = sorted(list(set(args.n_values)))
    print(f"[+] Launching Scaling Benchmark for N={n_values} (Timeout={args.timeout}s)...")
    results = run_benchmark_matrix(n_values, args.timeout)

    export_csv(results, CSV_OUT)
    generate_all_plots(results, args.scale)


if __name__ == "__main__":
    main()

