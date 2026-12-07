# shared code of eval_cnf.py, eval_beta.py and eval_tiling.py
# every run is one json line in results/<case>/results.jsonl

import json
import statistics
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_BIN = ROOT / "target/release/eval"
PROGRAMS = ROOT / "benches/cases/dull_programs"
RULES = ROOT / "benches/cases/rules"
RESULTS = ROOT / "results"

WARMUP = 1
REPS = 5

# limits per case study
LIMITS = {
    "cnf": {"time": 60, "nodes": 1_000_000, "iterations": 50, "scheduler": "simple"},
    # same as egg-rise
    "beta": {"time": 240, "nodes": 10_000_000, "iterations": 50, "scheduler": "simple"},
    "tiling": {"time": 60, "nodes": 1_000_000, "iterations": 50, "scheduler": "simple"},
}


def build():
    subprocess.run(["cargo", "build", "--release", "--bin", "eval"], cwd=ROOT, check=True)


def run(case, system, start, *, dull=None, rules=None, goal=None, input_name="", size=None,
        cost=None, trace=False, warmup=WARMUP, reps=REPS, limits=None):
    """Runs one input, returns one record per repetition"""
    limits = limits or LIMITS[case]
    command = [
        str(EVAL_BIN), "--system", system, "--case", case, "--input", input_name, "--start", start,
        "--time", str(limits["time"]), "--nodes", str(limits["nodes"]),
        "--iterations", str(limits["iterations"]), "--scheduler", limits["scheduler"],
        "--warmup", str(warmup), "--reps", str(reps),
    ]
    if size is not None:
        command += ["--size", str(size)]
    if dull:
        command += ["--dull", str(dull)]
    if rules:
        command += ["--rules", str(rules)]
    if goal:
        command += ["--goal", goal]
    if cost:
        command += ["--cost", cost]
    if trace:
        command.append("--trace")

    # egg checks the time limit only between iterations
    process_timeout = (limits["time"] + 30) * (warmup + reps)
    base = {"case": case, "input": input_name, "size": size, "system": system,
            "dull": str(dull) if dull else None, "rules": str(rules) if rules else None,
            "limits": limits}
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=process_timeout)
    except subprocess.TimeoutExpired:
        return [dict(base, rep=1, stop_reason="ProcessTimeout", goal_found=False if goal else None)]
    if out.returncode != 0:
        error = out.stderr.strip().splitlines()[-1:] or ["unknown error"]
        return [dict(base, rep=1, stop_reason="Crash", error=error[0],
                     goal_found=False if goal else None)]
    return [json.loads(line) for line in out.stdout.splitlines() if line.startswith("{")]


class ResultFile:
    """Writes records to results/<case>/<name>.jsonl, truncated on open"""

    def __init__(self, case, name="results"):
        self.path = RESULTS / case / f"{name}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("")

    def write(self, records, **extra):
        with self.path.open("a") as f:
            for record in records:
                f.write(json.dumps(dict(record, **extra)) + "\n")


def load(case, name="results"):
    path = RESULTS / case / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def kept_records(case, systems, name="results"):
    """Records of the given systems from the last run, for --keep-baseline"""
    path = RESULTS / case / f"{name}.jsonl"
    kept = {}
    if path.exists():
        for record in load(case, name):
            if record.get("system") in systems:
                kept.setdefault((record["input"], record["system"]), []).append(record)
    return kept


def summarise(records, keys=("input", "system")):
    """One row per key with median times"""
    groups = {}
    for record in records:
        groups.setdefault(tuple(record.get(k) for k in keys), []).append(record)
    rows = []
    for key, group in groups.items():
        row = dict(group[0])
        row["reps"] = len(group)
        for field in ("t_total", "t_wall", "t_search", "t_apply", "t_rebuild", "first_cnf_time"):
            values = [r[field] for r in group if r.get(field) is not None]
            if values:
                row[field] = statistics.median(values)
                row[field + "_min"] = min(values)
                row[field + "_max"] = max(values)
        rows.append(row)
    return rows


def write_csv(rows, path, columns):
    import csv
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(c, "") for c in columns])


# same colour and marker per system in every figure, matplotlib default colours
SYSTEM_STYLE = {
    "egg": ("C0", "o"),
    "egg-rise explicit": ("C0", "o"),
    "egg-rise extraction": ("C4", "v"),
    "dull flat": ("C1", "s"),
    "dull explicit": ("C1", "s"),
    "dull rec-demorgan": ("C2", "^"),
    "dull extraction": ("C2", "^"),
    "dull recursive": ("C3", "D"),
    "dull strategy": ("C3", "D"),
    "dull": ("C3", "D"),
    "elevate": ("C5", "<"),
}

# marker for the first cnf in the traces
FIRST_CNF = {"marker": "x", "markersize": 7, "markeredgewidth": 1.3, "color": "black"}


# names used in the thesis
DISPLAY = {"dull flat": "Dull non-recursive", "dull rec-demorgan": "Dull recursive-demorgan",
           "dull strategy": "Dull recursive"}


def display_name(system):
    if system in DISPLAY:
        return DISPLAY[system]
    return "Dull" + system[4:] if system.startswith("dull") else system


def node_limit_line(ax, limit):
    """Dashed line at the node limit"""
    import matplotlib.transforms as transforms
    ax.axhline(limit, color="black", linestyle="--", linewidth=0.8, zorder=1)
    blend = transforms.blended_transform_factory(ax.transAxes, ax.transData)
    ax.text(0.99, limit, "node limit", transform=blend, ha="right", va="bottom", fontsize=7)


def plain_numbers(axis, decimals=0):
    """Plain tick labels with thousands separators instead of 1e6"""
    from matplotlib.ticker import FuncFormatter
    if decimals is None:
        axis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,g}"))
    else:
        axis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.{decimals}f}"))
    axis.set_minor_formatter(FuncFormatter(lambda x, _: ""))


def plot_style():
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "serif",
        "font.size": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.figsize": (5.5, 3.2),
        "savefig.bbox": "tight",
        "svg.fonttype": "none",
    })
    return plt


def save_figure(fig, name, directory=None):
    """Svg and png to results/ or to directory"""
    directory = directory or RESULTS
    directory.mkdir(parents=True, exist_ok=True)
    fig.savefig(directory / f"{name}.svg")
    fig.savefig(directory / f"{name}.png", dpi=150)
