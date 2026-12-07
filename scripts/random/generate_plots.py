#!/usr/bin/env python3
"""
Publication-Quality Plot and Table Generator for Koehler (egg-rise) vs Dull-lang.
Uses standard matplotlib for clean, academic-style figures.

Differentiates evaluation cases into problem categories:
  1. Lambda Reduction (7 Compositions)
  2. Map Fission (5 Functions)
  3. Binomial Separation (2D Stencil)

Outputs:
  - report/koehler_enodes_comparison.svg   (Categorized combined Nodes chart)
  - report/koehler_runtime_comparison.svg  (Categorized combined Runtime chart)
  - report/koehler_nodes_reduction.svg     (Differentiated: Reduction Nodes)
  - report/koehler_nodes_fission.svg       (Differentiated: Fission Nodes)
  - report/koehler_nodes_binomial.svg      (Differentiated: Binomial Nodes)
  - report/koehler_runtime_reduction.svg   (Differentiated: Reduction Runtime)
  - report/koehler_runtime_fission.svg     (Differentiated: Fission Runtime)
  - report/koehler_runtime_binomial.svg    (Differentiated: Binomial Runtime)
  - report/koehler_plots.tex               (LaTeX subfigures + combined figure)
  - report/koehler_summary_table.tex       (Academic booktabs LaTeX summary table)
  - report/koehler_summary_table.md        (Markdown global summary table)
"""

import csv
import math
import os
import sys

# Ensure matplotlib configuration directory is writable
if "MPLCONFIGDIR" not in os.environ:
    os.environ["MPLCONFIGDIR"] = "/tmp/matplotlib"

# Auto-activate local .venv if matplotlib is not available in system Python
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

CSV_PATH = "report/koehler_vs_egg_rise.csv"
OUT_SVG_NODES = "report/koehler_enodes_comparison.svg"
OUT_SVG_TIME = "report/koehler_runtime_comparison.svg"
OUT_TEX_PLOTS = "report/koehler_plots.tex"
OUT_TEX_TABLE = "report/koehler_summary_table.tex"
OUT_MD_TABLE = "report/koehler_summary_table.md"

GOAL_INFO = {
    "reduction": {
        "title": "Lambda Reduction",
        "subtitle": "7 Compositions (Church / Beta Reduction)",
        "short": "Reduction",
    },
    "fission": {
        "title": "Map Fission",
        "subtitle": "5 Chained Map Functions",
        "short": "Fission",
    },
    "binomial": {
        "title": "Binomial Separation (2D)",
        "subtitle": "2D Blur Stencil Filter",
        "short": "Binomial",
    },
}

VARIANT_ORDER = [
    ("extraction", "DeBruijn"),
    ("extraction", "name"),
    ("explicit", "DeBruijn"),
    ("explicit", "name"),
]

VARIANT_LABELS = {
    ("extraction", "DeBruijn"): "Extr+DB",
    ("extraction", "name"): "Extr+Name",
    ("explicit", "DeBruijn"): "Expl+DB",
    ("explicit", "name"): "Expl+Name",
}

# Standard academic color palette
COLOR_DULL = "#1f77b4"      # Classical academic blue
COLOR_KOEHLER = "#7f7f7f"   # Slate gray
COLOR_TIMEOUT_FACE = "#fee2e2"
COLOR_TIMEOUT_EDGE = "#dc2626"


def setup_plot_style():
    """Apply clean, academic styling to matplotlib."""
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 9.5,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.labelweight": "normal",
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "figure.titlesize": 13,
        "figure.titleweight": "bold",
        "figure.autolayout": False,
        "axes.edgecolor": "#4b5563",
        "axes.linewidth": 0.8,
        "grid.color": "#e5e7eb",
        "grid.linestyle": "--",
        "grid.linewidth": 0.7,
    })


def load_data(csv_path: str):
    rows = []
    with open(csv_path, "r") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows


def group_rows_by_goal(rows):
    grouped = {}
    for r in rows:
        g = r["goal"]
        if g not in grouped:
            grouped[g] = []
        grouped[g].append(r)
    return grouped


def format_node_label(val):
    if val is None or math.isnan(val):
        return ""
    if val >= 1_000_000:
        return f"{val/1_000_000:.1f}M"
    elif val >= 10_000:
        return f"{val/1_000:.0f}k"
    elif val >= 1_000:
        return f"{val/1_000:.1f}k"
    else:
        return f"{int(val)}"


def format_time_label(val_ms):
    if val_ms is None or math.isnan(val_ms):
        return ""
    if val_ms >= 10_000:
        return f"{val_ms/1_000:.0f}s"
    elif val_ms >= 1_000:
        return f"{val_ms/1_000:.1f}s"
    elif val_ms >= 1.0:
        return f"{val_ms:.1f}ms" if val_ms < 10 else f"{val_ms:.0f}ms"
    else:
        return f"{int(val_ms * 1000)}µs"


# ==============================================================================
# 1. Combined Categorized Plots (3 Subplots)
# ==============================================================================

def generate_combined_svg(rows, out_path: str, metric="nodes"):
    setup_plot_style()
    grouped = group_rows_by_goal(rows)
    goals = [g for g in ["reduction", "fission", "binomial"] if g in grouped]

    fig, axes = plt.subplots(1, len(goals), figsize=(12, 4.4), sharey=True)
    if len(goals) == 1:
        axes = [axes]

    bar_width = 0.35
    x_indices = np.arange(len(VARIANT_ORDER))
    variant_labels = [VARIANT_LABELS[v] for v in VARIANT_ORDER]

    if metric == "nodes":
        y_min, y_max = 1.0, 3_000_000.0
        ceil_val = 100_000.0
        y_label = "Total E-Nodes (log scale)"
        fig_title = "State Space Comparison: Koehler (egg-rise) vs. Dull"
    else:
        y_min, y_max = 0.05, 500_000.0
        ceil_val = 120_000.0
        y_label = "Execution Time [ms] (log scale)"
        fig_title = "Runtime Performance: Koehler (egg-rise) vs. Dull"

    for idx, (goal, ax) in enumerate(zip(goals, axes)):
        g_rows = { (r["substitution"], r["binding"]): r for r in grouped[goal] }
        info = GOAL_INFO.get(goal, {"title": goal.title(), "subtitle": ""})

        k_vals = []
        d_vals = []
        k_timeouts = []

        for v in VARIANT_ORDER:
            r = g_rows.get(v, {})
            k_to = (r.get("koehler_status") == "Timeout")
            k_timeouts.append(k_to)

            if metric == "nodes":
                kv = float(r["koehler_nodes"]) if (r.get("koehler_nodes") and not k_to) else None
                dv = float(r["dull_nodes"]) if r.get("dull_nodes") else None
            else:
                ks = float(r["koehler_time_seconds"]) if (r.get("koehler_time_seconds") and not k_to) else None
                kv = ks * 1000.0 if ks is not None else None
                dv = float(r["dull_time_ms"]) if r.get("dull_time_ms") else None

            k_vals.append(kv)
            d_vals.append(dv)

        # Plot Koehler bars (left)
        for i, (kv, is_to) in enumerate(zip(k_vals, k_timeouts)):
            bx = x_indices[i] - bar_width / 2
            if is_to:
                ax.bar(
                    bx, ceil_val, width=bar_width,
                    facecolor=COLOR_TIMEOUT_FACE, edgecolor=COLOR_TIMEOUT_EDGE,
                    hatch="///", linewidth=1.0, zorder=3,
                    label="Timeout" if (idx == 0 and i == 0) else ""
                )
                ax.text(
                    bx, ceil_val * 1.25, "TIMEOUT",
                    ha="center", va="bottom", fontsize=7, fontweight="bold",
                    color=COLOR_TIMEOUT_EDGE, rotation=0
                )
            elif kv is not None and kv > 0:
                ax.bar(
                    bx, kv, width=bar_width,
                    facecolor=COLOR_KOEHLER, edgecolor="#4b5563",
                    linewidth=0.8, zorder=3,
                    label="egg-rise" if (idx == 0 and i == 0) else ""
                )
                lbl = format_node_label(kv) if metric == "nodes" else format_time_label(kv)
                ax.text(
                    bx, kv * 1.25, lbl,
                    ha="center", va="bottom", fontsize=7.5,
                    color="#374151"
                )

        # Plot Dull bars (right)
        for i, dv in enumerate(d_vals):
            bx = x_indices[i] + bar_width / 2
            if dv is not None and dv > 0:
                ax.bar(
                    bx, dv, width=bar_width,
                    facecolor=COLOR_DULL, edgecolor="#0c4a6e",
                    linewidth=0.8, zorder=3,
                    label="Dull" if (idx == 0 and i == 0) else ""
                )
                lbl = format_node_label(dv) if metric == "nodes" else format_time_label(dv)
                ax.text(
                    bx, dv * 1.25, lbl,
                    ha="center", va="bottom", fontsize=7.5, fontweight="bold",
                    color="#0f172a"
                )

        ax.set_yscale("log")
        ax.set_ylim(y_min, y_max)
        ax.set_xticks(x_indices)
        ax.set_xticklabels(variant_labels)
        ax.set_title(info["title"], pad=8)
        ax.set_xlabel("Representation Variant", labelpad=6)
        ax.grid(True, which="major", axis="y", linestyle="--", alpha=0.5, zorder=0)
        ax.set_axisbelow(True)

        # Remove top and right spines
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        if idx == 0:
            ax.set_ylabel(y_label)

    # Global legend
    handles, labels = axes[0].get_legend_handles_labels()
    # Ensure standard legend order: egg-rise, Dull, Timeout
    order_dict = {"egg-rise": 0, "Dull": 1, "Timeout": 2}
    sorted_pairs = sorted(zip(handles, labels), key=lambda p: order_dict.get(p[1], 99))
    if sorted_pairs:
        h_sorted, l_sorted = zip(*sorted_pairs)
        fig.legend(
            h_sorted, l_sorted,
            loc="upper center", bbox_to_anchor=(0.5, 1.02),
            ncol=3, frameon=True, framealpha=0.95, edgecolor="#d1d5db"
        )

    fig.suptitle(fig_title, y=1.09, fontsize=12.5, fontweight="bold")
    fig.tight_layout()

    # Save SVG and PNG
    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] Categorized combined chart generated: {out_path} and {png_path}")


# ==============================================================================
# 2. Individual Differentiated Plots per Benchmark Case
# ==============================================================================

def generate_case_svg(rows, goal_key, out_path: str, metric="nodes"):
    """Generate a dedicated 4-variant bar chart specifically for ONE problem domain using matplotlib."""
    setup_plot_style()
    g_rows = { (r["substitution"], r["binding"]): r for r in rows if r["goal"] == goal_key }
    if not g_rows:
        return

    info = GOAL_INFO.get(goal_key, {"title": goal_key.title(), "subtitle": "", "short": goal_key})

    fig, ax = plt.subplots(figsize=(6, 4.2))

    bar_width = 0.35
    x_indices = np.arange(len(VARIANT_ORDER))
    variant_labels = [VARIANT_LABELS[v] for v in VARIANT_ORDER]

    if metric == "nodes":
        y_min, y_max = 1.0, 3_000_000.0
        ceil_val = 100_000.0
        y_label = "Total E-Nodes (log scale)"
        title = f"{info['short']}: E-Nodes ({info['title']})"
    else:
        y_min, y_max = 0.05, 500_000.0
        ceil_val = 120_000.0
        y_label = "Execution Time [ms] (log scale)"
        title = f"{info['short']}: Runtime ({info['title']})"

    k_vals = []
    d_vals = []
    k_timeouts = []

    for v in VARIANT_ORDER:
        r = g_rows.get(v, {})
        k_to = (r.get("koehler_status") == "Timeout")
        k_timeouts.append(k_to)

        if metric == "nodes":
            kv = float(r["koehler_nodes"]) if (r.get("koehler_nodes") and not k_to) else None
            dv = float(r["dull_nodes"]) if r.get("dull_nodes") else None
        else:
            ks = float(r["koehler_time_seconds"]) if (r.get("koehler_time_seconds") and not k_to) else None
            kv = ks * 1000.0 if ks is not None else None
            dv = float(r["dull_time_ms"]) if r.get("dull_time_ms") else None

        k_vals.append(kv)
        d_vals.append(dv)

    for i, (kv, is_to) in enumerate(zip(k_vals, k_timeouts)):
        bx = x_indices[i] - bar_width / 2
        if is_to:
            ax.bar(
                bx, ceil_val, width=bar_width,
                facecolor=COLOR_TIMEOUT_FACE, edgecolor=COLOR_TIMEOUT_EDGE,
                hatch="///", linewidth=1.0, zorder=3,
                label="Timeout" if i == 0 else ""
            )
            ax.text(
                bx, ceil_val * 1.3, "TIMEOUT",
                ha="center", va="bottom", fontsize=7.5, fontweight="bold",
                color=COLOR_TIMEOUT_EDGE
            )
        elif kv is not None and kv > 0:
            ax.bar(
                bx, kv, width=bar_width,
                facecolor=COLOR_KOEHLER, edgecolor="#4b5563",
                linewidth=0.8, zorder=3,
                label="egg-rise" if i == 0 else ""
            )
            lbl = format_node_label(kv) if metric == "nodes" else format_time_label(kv)
            ax.text(
                bx, kv * 1.3, lbl,
                ha="center", va="bottom", fontsize=8,
                color="#374151"
            )

    for i, dv in enumerate(d_vals):
        bx = x_indices[i] + bar_width / 2
        if dv is not None and dv > 0:
            ax.bar(
                bx, dv, width=bar_width,
                facecolor=COLOR_DULL, edgecolor="#0c4a6e",
                linewidth=0.8, zorder=3,
                label="Dull" if i == 0 else ""
            )
            lbl = format_node_label(dv) if metric == "nodes" else format_time_label(dv)
            ax.text(
                bx, dv * 1.3, lbl,
                ha="center", va="bottom", fontsize=8, fontweight="bold",
                color="#0f172a"
            )

    ax.set_yscale("log")
    ax.set_ylim(y_min, y_max)
    ax.set_xticks(x_indices)
    ax.set_xticklabels(variant_labels)
    ax.set_title(title, pad=10)
    ax.set_xlabel("Representation Variant", labelpad=6)
    ax.set_ylabel(y_label)
    ax.grid(True, which="major", axis="y", linestyle="--", alpha=0.5, zorder=0)
    ax.set_axisbelow(True)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(loc="upper left", frameon=True, framealpha=0.95, edgecolor="#d1d5db")
    fig.tight_layout()

    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] Differentiated case chart generated: {out_path} and {png_path}")


def generate_goal_4panel_svg(rows, goal_key, out_path):
    """Generate a 4-panel (2x2 grid) SVG comparing egg-rise vs Dull across the 4 variants for a specific ruleset."""
    setup_plot_style()
    g_rows = { (r["substitution"], r["binding"]): r for r in rows if r["goal"] == goal_key }
    info = GOAL_INFO.get(goal_key, {"title": goal_key.title(), "subtitle": "", "short": goal_key.title()})

    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    grid_layout = [
        (("extraction", "DeBruijn"), axes[0, 0]),
        (("extraction", "name"), axes[0, 1]),
        (("explicit", "DeBruijn"), axes[1, 0]),
        (("explicit", "name"), axes[1, 1]),
    ]

    for variant_tuple, ax in grid_layout:
        v_label = VARIANT_LABELS[variant_tuple]
        r = g_rows.get(variant_tuple, {})
        is_to = (r.get("koehler_status") == "Timeout")

        k_nodes = float(r["koehler_nodes"]) if (r.get("koehler_nodes") and not is_to) else None
        d_nodes = float(r["dull_nodes"]) if r.get("dull_nodes") else None

        bar_width = 0.4
        positions = [0, 1]
        labels = ["egg-rise", "Dull"]

        # egg-rise bar
        if is_to:
            ax.bar(0, 100_000, width=bar_width, facecolor=COLOR_TIMEOUT_FACE,
                   edgecolor=COLOR_TIMEOUT_EDGE, hatch="///", linewidth=1.0)
            ax.text(0, 120_000, "TIMEOUT", ha="center", va="bottom", fontsize=8,
                    fontweight="bold", color=COLOR_TIMEOUT_EDGE)
        elif k_nodes is not None and k_nodes > 0:
            ax.bar(0, k_nodes, width=bar_width, facecolor=COLOR_KOEHLER,
                   edgecolor="#4b5563", linewidth=0.8)
            ax.text(0, k_nodes * 1.3, format_node_label(k_nodes), ha="center",
                    va="bottom", fontsize=8, color="#374151")

        # Dull bar
        if d_nodes is not None and d_nodes > 0:
            ax.bar(1, d_nodes, width=bar_width, facecolor=COLOR_DULL,
                   edgecolor="#0c4a6e", linewidth=0.8)
            ax.text(1, d_nodes * 1.3, format_node_label(d_nodes), ha="center",
                    va="bottom", fontsize=8, fontweight="bold", color="#0f172a")

        ax.set_yscale("log")
        ax.set_ylim(1, 3_000_000)
        ax.set_xticks(positions)
        ax.set_xticklabels(labels)
        ax.set_ylabel("Total E-Nodes (log)")
        ax.set_title(f"{info['short']}: {v_label}", pad=8)
        ax.grid(True, which="major", axis="y", linestyle="--", alpha=0.5, zorder=0)
        ax.set_axisbelow(True)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle(f"{info['short']}: 4-Panel Representation Comparison ({info['title']})",
                 fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout()

    fig.savefig(out_path, format="svg", bbox_inches="tight")
    png_path = out_path[:-4] + ".png" if out_path.endswith(".svg") else out_path + ".png"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"[+] 4-panel ruleset chart generated: {out_path} and {png_path}")


# ==============================================================================
# 3. Academic LaTeX Table (Booktabs)
# ==============================================================================

def generate_latex_table(rows, out_path: str):
    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(r"% LaTeX Table: Koehler (egg-rise) vs Dull-lang Global Benchmark Summary")
    tex.append(r"% Include in thesis via: \input{koehler_summary_table.tex}")
    tex.append(r"% Requires: \usepackage{booktabs}, \usepackage{multirow}")
    tex.append(r"% ==============================================================================")
    tex.append(r"\begin{table}[htbp]")
    tex.append(r"  \centering")
    tex.append(r"  \small")
    tex.append(r"  \begin{tabular}{llccrrrr}")
    tex.append(r"    \toprule")
    tex.append(r"    & & \multicolumn{3}{c}{\textbf{K\"ohler (\texttt{egg-rise})}} & \multicolumn{2}{c}{\textbf{Dull Language}} & \\")
    tex.append(r"    \cmidrule(lr){3-5} \cmidrule(lr){6-7}")
    tex.append(r"    \textbf{Problem Domain} & \textbf{Variant} & \textbf{Status} & \textbf{Nodes} & \textbf{Time} & \textbf{Nodes} & \textbf{Time} & \textbf{Ratio} \\")
    tex.append(r"    \midrule")

    grouped = group_rows_by_goal(rows)
    for g_idx, (goal, g_rows) in enumerate(grouped.items()):
        info = GOAL_INFO.get(goal, {"short": goal.title()})
        tex.append(f"    % --- {info['short']} ---")

        for r_idx, r in enumerate(g_rows):
            v_key = (r["substitution"], r["binding"])
            v_label = VARIANT_LABELS.get(v_key, f"{r['substitution']}+{r['binding']}")

            prefix = f"    \\multirow{{4}}{{*}}{{\\textbf{{{info['short']}}}}} " if r_idx == 0 else "    "

            k_status = r["koehler_status"]
            if k_status == "Timeout":
                k_stat_tex = r"\textcolor{red}{\textbf{Timeout}}"
                k_nodes_tex = "--"
                k_time_tex = r"$>120$\,s"
                ratio_tex = r"\textbf{Solved}"
            else:
                k_stat_tex = "Solved"
                k_nodes_tex = f"{int(float(r['koehler_nodes'])):,}"
                k_s = float(r["koehler_time_seconds"])
                k_time_tex = f"{k_s*1000.0:.2f}\\,ms" if k_s >= 0.001 else f"{k_s*1e6:.0f}\\,\\textmu s"
                ratio_num = float(r.get("node_reduction_ratio", 1.0))
                ratio_tex = f"{ratio_num:,.1f}$\\times$" if ratio_num >= 10 else f"{ratio_num:.1f}$\\times$"

            d_nodes_tex = f"{int(float(r['dull_nodes'])):,}"
            d_ms = float(r["dull_time_ms"])
            d_time_tex = f"{d_ms:.2f}\\,ms" if d_ms >= 1.0 else f"{d_ms*1000.0:.0f}\\,\\textmu s"

            tex.append(f"{prefix}& {v_label} & {k_stat_tex} & {k_nodes_tex} & {k_time_tex} & {d_nodes_tex} & {d_time_tex} & {ratio_tex} \\\\")

        if g_idx < len(grouped) - 1:
            tex.append(r"    \midrule")

    tex.append(r"    \bottomrule")
    tex.append(r"  \end{tabular}")
    tex.append(r"  \caption{Comprehensive evaluation comparing K\"ohler's \texttt{egg-rise} and Dull across all 12 representation combinations (Table~5.3). Memory exhaustion and timeouts ($>2$\,min, $>2$\,GB RAM) in \texttt{egg-rise} are marked as \textcolor{red}{\textbf{Timeout}}. Dull successfully solves every case with up to $1{,}068\times$ state-space reduction.}")
    tex.append(r"  \label{tab:koehler_dull_summary}")
    tex.append(r"\end{table}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] Academic LaTeX table generated: {out_path}")


# ==============================================================================
# 4. LaTeX Subfigures for Differentiated Presentation
# ==============================================================================

def generate_latex_subfigures(rows, out_path: str):
    tex = []
    tex.append(r"% ==============================================================================")
    tex.append(r"% LaTeX PGFPlots: Differentiated Subfigures (Reduction, Fission, Binomial)")
    tex.append(r"% Include in thesis via: \input{koehler_plots.tex}")
    tex.append(r"% Requires: \usepackage{pgfplots}, \usepackage{subcaption}")
    tex.append(r"% ==============================================================================")

    # 1. E-Nodes Figure
    tex.append(r"\begin{figure*}[htbp]")
    tex.append(r"  \centering")

    grouped = group_rows_by_goal(rows)
    sub_width = 0.32

    for goal, g_rows in grouped.items():
        info = GOAL_INFO.get(goal, {"short": goal.title()})
        coords = [VARIANT_LABELS[(r["substitution"], r["binding"])] for r in g_rows]

        tex.append(f"  % --- Subfigure: {info['short']} Nodes ---")
        tex.append(f"  \\begin{{subfigure}}{{{sub_width}\\textwidth}}")
        tex.append(r"    \centering")
        tex.append(r"    \begin{tikzpicture}")
        tex.append(r"      \begin{axis}[")
        tex.append(r"        ybar,")
        tex.append(r"        ymode=log,")
        tex.append(r"        log basis y={10},")
        tex.append(r"        width=\textwidth,")
        tex.append(r"        height=5.2cm,")
        tex.append(r"        ymin=1, ymax=200000,")
        tex.append(r"        ylabel={E-Nodes (log scale)},")
        tex.append(r"        symbolic x coords={" + ", ".join(coords) + "},")
        tex.append(r"        xtick=data,")
        tex.append(r"        x tick label style={rotate=45, anchor=east, font=\scriptsize},")
        tex.append(r"        bar width=6pt,")
        tex.append(r"        legend style={at={(0.5,1.18)}, anchor=south, legend columns=-1, font=\tiny},")
        tex.append(r"        grid=major,")
        tex.append(r"        grid style={dashed, gray!25},")
        tex.append(r"      ]")

        tex.append(r"      \addplot[fill=gray!70, draw=gray!90] coordinates {")
        for r, coord in zip(g_rows, coords):
            if r["koehler_status"] == "Timeout":
                tex.append(f"        ({coord}, 100000)")
            else:
                tex.append(f"        ({coord}, {r['koehler_nodes']})")
        tex.append(r"      };")
        tex.append(r"      \addlegendentry{\texttt{egg-rise}}")

        tex.append(r"      \addplot[fill=blue!60, draw=blue!90] coordinates {")
        for r, coord in zip(g_rows, coords):
            tex.append(f"        ({coord}, {r['dull_nodes']})")
        tex.append(r"      };")
        tex.append(r"      \addlegendentry{Dull}")

        tex.append(r"      \end{axis}")
        tex.append(r"    \end{tikzpicture}")
        tex.append(f"    \\caption{{{info['short']}}}")
        tex.append(f"    \\label{{fig:nodes_{goal}}}")
        tex.append(r"  \end{subfigure}\hfill")

    tex.append(r"  \caption{Differentiated state-space comparison (E-Nodes on log scale) across the three benchmark problem domains. Bars reaching the top ceiling ($100{,}000$) represent memory exhaustion or timeouts ($>2$\,min) in \texttt{egg-rise}.}")
    tex.append(r"  \label{fig:koehler_differentiated_nodes}")
    tex.append(r"\end{figure*}")
    tex.append("")

    # 2. Runtime Figure
    tex.append(r"\begin{figure*}[htbp]")
    tex.append(r"  \centering")

    for goal, g_rows in grouped.items():
        info = GOAL_INFO.get(goal, {"short": goal.title()})
        coords = [VARIANT_LABELS[(r["substitution"], r["binding"])] for r in g_rows]

        tex.append(f"  % --- Subfigure: {info['short']} Runtime ---")
        tex.append(f"  \\begin{{subfigure}}{{{sub_width}\\textwidth}}")
        tex.append(r"    \centering")
        tex.append(r"    \begin{tikzpicture}")
        tex.append(r"      \begin{axis}[")
        tex.append(r"        ybar,")
        tex.append(r"        ymode=log,")
        tex.append(r"        log basis y={10},")
        tex.append(r"        width=\textwidth,")
        tex.append(r"        height=5.2cm,")
        tex.append(r"        ymin=0.1, ymax=200000,")
        tex.append(r"        ylabel={Time in ms (log scale)},")
        tex.append(r"        symbolic x coords={" + ", ".join(coords) + "},")
        tex.append(r"        xtick=data,")
        tex.append(r"        x tick label style={rotate=45, anchor=east, font=\scriptsize},")
        tex.append(r"        bar width=6pt,")
        tex.append(r"        legend style={at={(0.5,1.18)}, anchor=south, legend columns=-1, font=\tiny},")
        tex.append(r"        grid=major,")
        tex.append(r"        grid style={dashed, gray!25},")
        tex.append(r"      ]")

        tex.append(r"      \addplot[fill=orange!70, draw=orange!90] coordinates {")
        for r, coord in zip(g_rows, coords):
            if r["koehler_status"] == "Timeout":
                tex.append(f"        ({coord}, 120000)")
            else:
                k_s = float(r["koehler_time_seconds"])
                tex.append(f"        ({coord}, {k_s * 1000.0:.3f})")
        tex.append(r"      };")
        tex.append(r"      \addlegendentry{\texttt{egg-rise}}")

        tex.append(r"      \addplot[fill=green!60!black, draw=green!90!black] coordinates {")
        for r, coord in zip(g_rows, coords):
            tex.append(f"        ({coord}, {float(r['dull_time_ms']):.3f})")
        tex.append(r"      };")
        tex.append(r"      \addlegendentry{Dull}")

        tex.append(r"      \end{axis}")
        tex.append(r"    \end{tikzpicture}")
        tex.append(f"    \\caption{{{info['short']}}}")
        tex.append(f"    \\label{{fig:runtime_{goal}}}")
        tex.append(r"  \end{subfigure}\hfill")

    tex.append(r"  \caption{Differentiated runtime comparison (execution time in milliseconds on log scale) across the three benchmark problem domains. Bars reaching the top ceiling ($120{,}000$\,ms) represent timeouts ($>2$\,min) in \texttt{egg-rise}.}")
    tex.append(r"  \label{fig:koehler_differentiated_runtime}")
    tex.append(r"\end{figure*}")

    with open(out_path, "w") as f:
        f.write("\n".join(tex))
    print(f"[+] Differentiated LaTeX subfigures generated: {out_path}")


# ==============================================================================
# 5. Markdown Summary Table
# ==============================================================================

def generate_markdown_table(rows, out_path: str):
    md = []
    md.append("# Koehler (egg-rise) vs. Dull-lang: Benchmark Comparison\n")
    md.append("| Problem Domain | Variant | egg-rise Status | egg-rise Nodes | egg-rise Time | Dull Status | Dull Nodes | Dull Time | Node Reduction |\n")
    md.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")

    grouped = group_rows_by_goal(rows)
    for goal, g_rows in grouped.items():
        info = GOAL_INFO.get(goal, {"short": goal.title()})
        for r in g_rows:
            v_key = (r["substitution"], r["binding"])
            v_label = VARIANT_LABELS.get(v_key, f"{r['substitution']}+{r['binding']}")

            k_status = "**Timeout**" if r["koehler_status"] == "Timeout" else "Solved"
            k_nodes = f"{int(float(r['koehler_nodes'])):,}" if r.get("koehler_nodes") else "-"
            k_s = float(r["koehler_time_seconds"]) if r.get("koehler_time_seconds") else None
            k_time = f"{k_s*1000.0:.2f} ms" if k_s and k_s >= 0.001 else (f"{k_s*1e6:.0f} µs" if k_s else ">120 s")

            d_status = "Solved" if r.get("dull_matched") else "Failed"
            d_nodes = f"{int(float(r['dull_nodes'])):,}" if r.get("dull_nodes") else "-"
            d_ms = float(r["dull_time_ms"]) if r.get("dull_time_ms") else None
            d_time = f"{d_ms:.2f} ms" if d_ms and d_ms >= 1.0 else (f"{d_ms*1000.0:.0f} µs" if d_ms else "-")

            ratio = r.get("node_reduction_ratio", "-")
            if ratio and ratio != "-":
                ratio = f"**{float(ratio):,.1f}x**" if float(ratio) >= 10 else f"{float(ratio):.1f}x"
            else:
                ratio = "**Solved (egg TO)**"

            md.append(f"| **{info['short']}** | `{v_label}` | {k_status} | {k_nodes} | {k_time} | {d_status} | {d_nodes} | {d_time} | {ratio} |\n")

    with open(out_path, "w") as f:
        f.writelines(md)
    print(f"[+] Markdown summary table generated: {out_path}")


# ==============================================================================
# Main
# ==============================================================================

def main():
    if not os.path.exists(CSV_PATH):
        print(f"Error: {CSV_PATH} not found. Run scripts/compare_koehler.py first.", file=sys.stderr)
        sys.exit(1)

    rows = load_data(CSV_PATH)
    print(f"[+] Loaded {len(rows)} benchmark entries from {CSV_PATH}")

    # 1. Combined categorized plots (using matplotlib)
    generate_combined_svg(rows, OUT_SVG_NODES, metric="nodes")
    generate_combined_svg(rows, OUT_SVG_TIME, metric="time")

    # 2. Individual differentiated plots and 4-panel representations per domain
    for goal in ["reduction", "fission", "binomial"]:
        generate_case_svg(rows, goal, f"report/koehler_nodes_{goal}.svg", metric="nodes")
        generate_case_svg(rows, goal, f"report/koehler_runtime_{goal}.svg", metric="time")
        generate_goal_4panel_svg(rows, goal, f"report/koehler_{goal}_cases_4panel.svg")

    # 3. Academic LaTeX Subfigures and Tables
    generate_latex_subfigures(rows, OUT_TEX_PLOTS)
    generate_latex_table(rows, OUT_TEX_TABLE)

    # 4. Global Markdown Summary Table
    generate_markdown_table(rows, OUT_MD_TABLE)

    print("\n[+] All differentiated matplotlib plots and academic tables successfully created in report/!")


if __name__ == "__main__":
    main()
