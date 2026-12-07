#!/usr/bin/env python3
"""
Comparison script between Thomas Koehler's PhD thesis benchmarks (egg-rise)
and Dull-lang implementations of Table 5.3 (Section 5.5).

Extracts and aligns:
  - Correctness / Solved status (normal form reached vs timeout/divergence)
  - E-Graph state space size (Nodes, Classes, Compaction)
  - Convergence iterations
  - Applied rule count (Search exploration vs structured evaluation)
  - Runtime / Latency (high-precision time)
  - Peak Resident Memory (RAM)
"""

import argparse
import glob
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional


@dataclass
class KoehlerResult:
    goal_raw: str
    goal: str
    substitution: str
    binding: str
    solved: bool
    iterations: Optional[int]
    nodes: Optional[int]
    classes: Optional[int]
    memo: Optional[int]
    rebuilds: Optional[int]
    rules_applied: Optional[int]
    time_seconds: Optional[float]
    wall_time: Optional[str]
    ram_kb: Optional[int]
    status: str  # "Solved", "Timeout", "OOM", "Failed"


@dataclass
class DullResult:
    case_name: str
    goal: str
    substitution: str
    binding: str
    matched: bool
    dull_nodes: Optional[int]
    dull_classes: Optional[int]
    dull_iterations: Optional[int]
    dull_mean_time: Optional[str]
    dull_time_ms: Optional[float]
    pure_egg_nodes: Optional[int]
    pure_egg_classes: Optional[int]
    pure_egg_iterations: Optional[int]
    pure_egg_mean_time: Optional[str]
    pure_egg_time_ms: Optional[float]


GOAL_MAP_KOEHLER = {
    "lambda-compose-many": "reduction",
    "map-fission-fusion": "fission",
    "base-to-scanline": "binomial",
}

CASE_MAP_DULL = {
    ("reduction", "extraction", "DeBruijn"): "koehler_reduction_7_compositions.md",
    ("reduction", "explicit", "DeBruijn"): "koehler_reduction_7_compositions_explicit_debruijn.md",
    ("reduction", "explicit", "name"): "koehler_reduction_7_compositions_explicit_name.md",
    ("reduction", "extraction", "name"): "koehler_reduction_7_compositions_extraction_name.md",
    ("fission", "extraction", "DeBruijn"): "koehler_map_fission_5_functions.md",
    ("fission", "explicit", "DeBruijn"): "koehler_map_fission_5_functions_explicit_debruijn.md",
    ("fission", "explicit", "name"): "koehler_map_fission_5_functions_explicit_name.md",
    ("fission", "extraction", "name"): "koehler_map_fission_5_functions_extraction_name.md",
    ("binomial", "extraction", "DeBruijn"): "koehler_binomial_separation_2d.md",
    ("binomial", "explicit", "DeBruijn"): "koehler_binomial_separation_2d_explicit_debruijn.md",
    ("binomial", "explicit", "name"): "koehler_binomial_separation_2d_explicit_name.md",
    ("binomial", "extraction", "name"): "koehler_binomial_separation_2d_extraction_name.md",
}


def parse_time_to_ms(time_str: str) -> Optional[float]:
    """Parse time string like '8.56 ms', '505.21 µs', '1.20 s' into milliseconds."""
    if not time_str or time_str == "-":
        return None
    time_str = time_str.strip()
    match = re.match(r"([0-9\.]+)\s*(µs|us|ms|s)", time_str)
    if not match:
        return None
    val = float(match.group(1))
    unit = match.group(2)
    if unit in ("µs", "us"):
        return val / 1000.0
    elif unit == "ms":
        return val
    elif unit == "s":
        return val * 1000.0
    return None


def parse_koehler_file(filepath: str) -> Optional[KoehlerResult]:
    basename = os.path.basename(filepath)
    parts = basename.split("_")
    if len(parts) != 3:
        return None

    goal_raw, subs, bind = parts[0], parts[1], parts[2]
    goal = GOAL_MAP_KOEHLER.get(goal_raw, goal_raw)

    with open(filepath, "r", errors="ignore") as f:
        content = f.read()

    is_done = 'Other("Done")' in content
    is_timeout = "Command exited with non-zero status 124" in content or "TERM" in content

    status = "Solved" if is_done else ("Timeout" if is_timeout else "Failed")

    iter_m = re.search(r"Iterations:\s*([0-9]+)", content)
    iterations = int(iter_m.group(1)) if iter_m else None

    size_m = re.search(r"Egraph size:\s*([0-9]+)\s*nodes,\s*([0-9]+)\s*classes", content)
    nodes = int(size_m.group(1)) if size_m else None
    classes = int(size_m.group(2)) if size_m else None

    memo_m = re.search(r"([0-9]+)\s*memo", content)
    memo = int(memo_m.group(1)) if memo_m else None

    rebuilds_m = re.search(r"Rebuilds:\s*([0-9]+)", content)
    rebuilds = int(rebuilds_m.group(1)) if rebuilds_m else None

    rules_m = re.search(r"applied rules:\s*([0-9]+)", content)
    rules_applied = int(rules_m.group(1)) if rules_m else None

    time_m = re.search(r"Total time:\s*([0-9\.]+)", content)
    time_seconds = float(time_m.group(1)) if time_m else None

    wall_m = re.search(r"([0-9:]+\.[0-9]+)\s*\[h:\]m:s", content)
    wall_time = wall_m.group(1) if wall_m else None

    ram_m = re.search(r"([0-9]+)\s*Kbytes", content)
    ram_kb = int(ram_m.group(1)) if ram_m else None

    return KoehlerResult(
        goal_raw=goal_raw,
        goal=goal,
        substitution=subs,
        binding=bind,
        solved=is_done,
        iterations=iterations,
        nodes=nodes,
        classes=classes,
        memo=memo,
        rebuilds=rebuilds,
        rules_applied=rules_applied,
        time_seconds=time_seconds,
        wall_time=wall_time,
        ram_kb=ram_kb,
        status=status,
    )


def parse_dull_case_report(filepath: str, goal: str, subs: str, bind: str) -> Optional[DullResult]:
    if not os.path.exists(filepath):
        return None

    with open(filepath, "r", errors="ignore") as f:
        content = f.read()

    case_name = os.path.splitext(os.path.basename(filepath))[0]
    matched = ("✔ Matched" in content or "✅ Matched" in content or "Dull Match: ✅" in content) and not ("**Dull** | `(Var Z)`" in content or ("**Dull**" in content and "X Mismatch" in content.split("**Dull**")[-1].splitlines()[0]))

    # Section 3: E-Graph Size & Iteration Statistics table
    # | **Pure Egg** | 4784 | 2340 | 30 |
    # | **Dull** | 38 | 36 | 2 |
    pure_nodes, pure_classes, pure_iters = None, None, None
    dull_nodes, dull_classes, dull_iters = None, None, None

    pure_row = re.search(r"\|\s*\*\*Pure Egg\*\*\s*\|\s*([0-9]+)\s*\|\s*([0-9]+)\s*\|\s*([0-9]+)\s*\|", content)
    if pure_row:
        pure_nodes = int(pure_row.group(1))
        pure_classes = int(pure_row.group(2))
        pure_iters = int(pure_row.group(3))

    dull_row = re.search(r"\|\s*\*\*Dull\*\*\s*\|\s*([0-9]+)\s*\|\s*([0-9]+)\s*\|\s*([0-9]+)\s*\|", content)
    if dull_row:
        dull_nodes = int(dull_row.group(1))
        dull_classes = int(dull_row.group(2))
        dull_iters = int(dull_row.group(3))

    # Section 4: Criterion Runtime Performance table
    # | **Pure Egg** | 5.13 ms | 4.82 ms | 812.90 µs |
    # | **Dull** | 8.56 ms | 8.55 ms | 35.73 µs |
    pure_egg_mean, dull_mean = None, None
    pure_time_row = re.search(r"\|\s*\*\*Pure Egg\*\*\s*\|\s*([0-9\.]+\s*(?:µs|us|ms|s))\s*\|", content)
    if pure_time_row:
        pure_egg_mean = pure_time_row.group(1).strip()

    dull_time_row = re.search(r"\|\s*\*\*Dull\*\*\s*\|\s*([0-9\.]+\s*(?:µs|us|ms|s))\s*\|", content)
    if dull_time_row:
        dull_mean = dull_time_row.group(1).strip()

    return DullResult(
        case_name=case_name,
        goal=goal,
        substitution=subs,
        binding=bind,
        matched=matched,
        dull_nodes=dull_nodes,
        dull_classes=dull_classes,
        dull_iterations=dull_iters,
        dull_mean_time=dull_mean,
        dull_time_ms=parse_time_to_ms(dull_mean) if dull_mean else None,
        pure_egg_nodes=pure_nodes,
        pure_egg_classes=pure_classes,
        pure_egg_iterations=pure_iters,
        pure_egg_mean_time=pure_egg_mean,
        pure_egg_time_ms=parse_time_to_ms(pure_egg_mean) if pure_egg_mean else None,
    )


def find_results_dirs(args: argparse.Namespace) -> tuple[str, str]:
    """Finds egg-rise and dull results directories."""
    egg_dir = args.egg_dir
    if not egg_dir:
        candidates = [
            "benches/koehler_upstream_results",
            "../egg-rise/results",
            "egg-rise/results",
        ]
        for c in candidates:
            if os.path.isdir(c) and glob.glob(os.path.join(c, "*")):
                egg_dir = c
                break
        if not egg_dir:
            egg_dir = "benches/koehler_upstream_results"

    dull_dir = args.dull_dir or "report/cases"
    return egg_dir, dull_dir


def load_all_results(egg_dir: str, dull_dir: str) -> List[tuple[KoehlerResult, Optional[DullResult]]]:
    """Loads and pairs all 12 benchmark cases."""
    koehler_map: Dict[tuple, KoehlerResult] = {}
    for f in sorted(glob.glob(os.path.join(egg_dir, "*"))):
        res = parse_koehler_file(f)
        if res:
            koehler_map[(res.goal, res.substitution, res.binding)] = res

    pairs = []
    # Standard ordering matching Thomas Koehler's Table 5.3
    goals = ["reduction", "fission", "binomial"]
    subs_list = ["extraction", "explicit"]
    bind_list = ["DeBruijn", "name"]

    for g in goals:
        for s in subs_list:
            for b in bind_list:
                key = (g, s, b)
                k_res = koehler_map.get(key)
                dull_report_file = CASE_MAP_DULL.get(key)
                d_res = None
                if dull_report_file:
                    full_path = os.path.join(dull_dir, dull_report_file)
                    d_res = parse_dull_case_report(full_path, g, s, b)

                if k_res:
                    pairs.append((k_res, d_res))

    return pairs


def format_table(pairs: List[tuple[KoehlerResult, Optional[DullResult]]]) -> str:
    """Format comprehensive comparison table in plain text."""
    lines = []
    header = (
        f"{'Benchmark':<10} | {'Subs':<10} | {'Bind':<8} | "
        f"{'Koehler Status':<13} | {'Koehler Nodes':<12} | {'Koehler Time':<11} | {'Koehler Rules':<12} | "
        f"{'Dull Match':<10} | {'Dull Nodes':<10} | {'Dull Time':<11} | {'Node Reduction':<14}"
    )
    sep = "-" * len(header)
    lines.append(sep)
    lines.append(header)
    lines.append(sep)

    for k, d in pairs:
        k_status = f"{'✔ Solved' if k.solved else ':( ' + k.status}"
        k_nodes = f"{k.nodes} / {k.classes}" if k.nodes is not None else "-"
        k_time = f"{k.time_seconds:.3f}s" if k.time_seconds is not None else (k.wall_time or "-")
        k_rules = str(k.rules_applied) if k.rules_applied is not None else "-"

        if d:
            d_match = "✔ Match" if d.matched else "X Miss"
            d_nodes = f"{d.dull_nodes} / {d.dull_classes}" if d.dull_nodes is not None else "-"
            d_time = d.dull_mean_time or "-"
            if k.nodes and d.dull_nodes:
                reduction = f"{k.nodes / d.dull_nodes:.1f}x fewer"
            else:
                reduction = "-"
        else:
            d_match, d_nodes, d_time, reduction = "-", "-", "-", "-"

        line = (
            f"{k.goal:<10} | {k.substitution:<10} | {k.binding:<8} | "
            f"{k_status:<13} | {k_nodes:<12} | {k_time:<11} | {k_rules:<12} | "
            f"{d_match:<10} | {d_nodes:<10} | {d_time:<11} | {reduction:<14}"
        )
        lines.append(line)

    lines.append(sep)
    return "\n".join(lines)


def format_markdown(pairs: List[tuple[KoehlerResult, Optional[DullResult]]]) -> str:
    """Format GitHub-flavored Markdown table for thesis inclusion."""
    lines = [
        "### Koehler (egg-rise) vs Dull Language: Comprehensive Benchmark Comparison",
        "",
        "| Goal | Substitution | Representation | Koehler Status | Koehler E-Nodes | Koehler Rules | Koehler Time | Dull Match | Dull E-Nodes | Dull Iter | Dull Runtime | Space Savings |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for k, d in pairs:
        k_status = "✔ Solved" if k.solved else f"X {k.status}"
        k_nodes = f"{k.nodes:,}" if k.nodes is not None else "-"
        k_rules = f"{k.rules_applied:,}" if k.rules_applied is not None else "-"
        k_time = f"{k.time_seconds:.3f}s" if k.time_seconds is not None else (k.wall_time or "-")

        if d:
            d_match = "✔ Matched" if d.matched else "X Mismatch"
            d_nodes = f"{d.dull_nodes}" if d.dull_nodes is not None else "-"
            d_iters = f"{d.dull_iterations}" if d.dull_iterations is not None else "-"
            d_time = d.dull_mean_time or "-"
            if k.nodes and d.dull_nodes and d.dull_nodes > 0:
                reduction = f"**{k.nodes / d.dull_nodes:,.1f}×**"
            else:
                reduction = "-"
        else:
            d_match, d_nodes, d_iters, d_time, reduction = "-", "-", "-", "-", "-"

        lines.append(
            f"| `{k.goal}` | {k.substitution} | {k.binding} | {k_status} | {k_nodes} | {k_rules} | {k_time} | {d_match} | {d_nodes} | {d_iters} | {d_time} | {reduction} |"
        )

    return "\n".join(lines)


def format_csv(pairs: List[tuple[KoehlerResult, Optional[DullResult]]]) -> str:
    """Export as clean CSV for data processing or plotting."""
    header = [
        "goal",
        "substitution",
        "binding",
        "koehler_solved",
        "koehler_status",
        "koehler_nodes",
        "koehler_classes",
        "koehler_iterations",
        "koehler_rules_applied",
        "koehler_time_seconds",
        "koehler_ram_kb",
        "dull_matched",
        "dull_nodes",
        "dull_classes",
        "dull_iterations",
        "dull_time_ms",
        "node_reduction_ratio",
    ]
    lines = [",".join(header)]
    for k, d in pairs:
        ratio = f"{k.nodes / d.dull_nodes:.2f}" if (k.nodes and d and d.dull_nodes) else ""
        row = [
            k.goal,
            k.substitution,
            k.binding,
            str(k.solved),
            k.status,
            str(k.nodes or ""),
            str(k.classes or ""),
            str(k.iterations or ""),
            str(k.rules_applied or ""),
            f"{k.time_seconds:.6f}" if k.time_seconds is not None else "",
            str(k.ram_kb or ""),
            str(d.matched if d else ""),
            str(d.dull_nodes if d else ""),
            str(d.dull_classes if d else ""),
            str(d.dull_iterations if d else ""),
            f"{d.dull_time_ms:.4f}" if (d and d.dull_time_ms is not None) else "",
            ratio,
        ]
        lines.append(",".join(row))
    return "\n".join(lines)


def format_json(pairs: List[tuple[KoehlerResult, Optional[DullResult]]]) -> str:
    """Export complete results as structured JSON."""
    data = []
    for k, d in pairs:
        data.append({
            "koehler": asdict(k),
            "dull": asdict(d) if d else None,
        })
    return json.dumps(data, indent=2)


def main():
    parser = argparse.ArgumentParser(
        description="Extract and compare benchmark metrics between Thomas Koehler's egg-rise and Dull-lang."
    )
    parser.add_argument("--egg-dir", help="Path to egg-rise results directory.")
    parser.add_argument("--dull-dir", help="Path to Dull report/cases directory.")
    parser.add_argument(
        "--format",
        choices=["table", "markdown", "csv", "json"],
        default="table",
        help="Output format (default: table).",
    )
    parser.add_argument("-o", "--output", help="Write output to file instead of stdout.")

    args = parser.parse_args()

    egg_dir, dull_dir = find_results_dirs(args)
    pairs = load_all_results(egg_dir, dull_dir)

    if not pairs:
        print(f"Error: No benchmark results found in egg_dir='{egg_dir}' and dull_dir='{dull_dir}'", file=sys.stderr)
        sys.exit(1)

    if args.format == "markdown":
        out = format_markdown(pairs)
    elif args.format == "csv":
        out = format_csv(pairs)
    elif args.format == "json":
        out = format_json(pairs)
    else:
        out = format_table(pairs)

    if args.output:
        with open(args.output, "w") as f:
            f.write(out + "\n")
        print(f"[+] Output successfully written to {args.output}")
    else:
        print(out)


if __name__ == "__main__":
    main()
