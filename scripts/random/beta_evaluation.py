# .venv/bin/python scripts/beta_evaluation.py       # run everything, then table and plots
# .venv/bin/python scripts/beta_evaluation.py plot  # only table and plots from results.jsonl

import json
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from egg_rise_to_dull import translate  # noqa: E402

egg_path = Path.home() / "Documents/UniTU/Thesis/egg-rise"
dull_path = Path(__file__).resolve().parent.parent.parent
results_path = dull_path / "results/beta_evaluation"
timeout_s = 300  # for egg

# second value: case only needs beta and eta
cases = [
    ("beta_reduction_identity", True),
    ("beta_reduction_duplicate_arg", True),
    ("beta_reduction_church_two_identity", True),
    # ("beta_reduction_skk_combinator", True),
    ("simple-eta-reduction", True),
    ("lambda-under", True),
    ("lambda-compose-many", True),
    ("map-fission-fusion", False),
    ("base-to-scanline", False),
]

systems = ["egg-rise explicit", "egg-rise extraction", "Dull explicit", "Dull extraction", "Dull recursive"]
dull_files = {
    "Dull explicit": "explicit.dull",
    "Dull extraction": "extraction.dull",
    "Dull recursive": "recursive_core.dull",
}


def get_terms(case):
    # same terms as egg-rise
    result = subprocess.run(f"./target/release/egg-rise {case} extraction DeBruijn",
                            shell=True, cwd=egg_path, capture_output=True, text=True)
    start = result.stdout.split("start (db): ")[1].splitlines()[0]
    goal = result.stdout.split("goal  (db): ")[1].splitlines()[0]
    return translate(start), translate(goal)


def run_eggrise(case, mode):
    try:
        result = subprocess.run(f"./target/release/egg-rise {case} {mode} DeBruijn",
                                shell=True, cwd=egg_path, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"found": False, "stop_reason": "timeout", "iterations": None, "nodes": None, "time_seconds": None}
    text = result.stdout
    stop_reason = text.split("Stop reason: ")[1].splitlines()[0]
    return {
        "found": stop_reason == 'Other("Done")',
        "stop_reason": stop_reason,
        "iterations": int(text.split("Iterations: ")[1].splitlines()[0]),
        "nodes": int(text.split("Egraph size: ")[1].split(" nodes")[0]),
        "time_seconds": float(text.split("Total time: ")[1].splitlines()[0]),
    }


def run_dull(file, start, goal):
    try:
        result = subprocess.run(["./target/release/beta_bench", "--dull", f"benches/cases/dull_programs/beta/{file}",
                                 "--start", start, "--goal", goal],
                                cwd=dull_path, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"found": False, "stop_reason": "timeout", "iterations": None, "nodes": None, "time_seconds": None}
    return json.loads(result.stdout)


def run_all():
    subprocess.run("cargo build --release --bin beta_bench", shell=True, cwd=dull_path)
    subprocess.run("cargo build --release", shell=True, cwd=egg_path)
    results = []
    for case, only_core in cases:
        start, goal = get_terms(case)
        for system in systems:
            if system == "Dull recursive" and not only_core:
                continue
            print(f"Case: {case}, system: {system}")
            if system == "egg-rise explicit":
                result = run_eggrise(case, "explicit")
            elif system == "egg-rise extraction":
                result = run_eggrise(case, "extraction")
            else:
                result = run_dull(dull_files[system], start, goal)
            result["case"] = case
            result["system"] = system
            print(f"  {result}")
            results.append(result)
    results_path.mkdir(parents=True, exist_ok=True)
    with open(results_path / "results.jsonl", "w") as f:
        for result in results:
            f.write(json.dumps(result) + "\n")
    return results


def load_results():
    with open(results_path / "results.jsonl") as f:
        return [json.loads(line) for line in f]


def get_value(results, case, system, key):
    # -1 means the system did not reach the goal, 0 means it was not run
    for result in results:
        if result["case"] == case and result["system"] == system:
            if not result["found"]:
                return -1
            return result[key]
    return 0


def write_table(results):
    lines = ["| case | " + " | ".join(systems) + " |", "|---" * (len(systems) + 1) + "|"]
    for case, _ in cases:
        row = []
        for system in systems:
            nodes = get_value(results, case, system, "nodes")
            if nodes == 0:
                row.append("n/a")
            elif nodes == -1:
                row.append("no result")
            else:
                iterations = get_value(results, case, system, "iterations")
                time = get_value(results, case, system, "time_seconds")
                row.append(f"{nodes} nodes, {iterations} iterations, {time:.4f} s")
        lines.append(f"| {case} | " + " | ".join(row) + " |")
    with open(results_path / "results.md", "w") as f:
        f.write("\n".join(lines) + "\n")


def plot(results, key, ylabel, filename):
    x = np.arange(len(cases))
    width = 0.15

    fig, ax = plt.subplots(figsize=(12, 5), layout="constrained")
    for i, system in enumerate(systems):
        values = [get_value(results, case, system, key) for case, _ in cases]
        # missing results as x, log scale cannot show -1
        heights = [v if v > 0 else 0 for v in values]
        bars = ax.bar(x + (i - 2) * width, heights, width, label=system)
        for bar, v in zip(bars, values):
            if v == -1:
                ax.text(bar.get_x() + bar.get_width() / 2, 1e-5 if key == "time_seconds" else 2, "x",
                        ha="center")

    ax.set_yscale("log")
    if key == "nodes":
        ax.set_ylim(bottom=1)
    ax.set_ylabel(ylabel)
    ax.set_xticks(x)
    ax.set_xticklabels([case for case, _ in cases], rotation=20, ha="right")
    ax.legend(loc="upper left")
    plt.savefig(results_path / filename)
    plt.close(fig)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "plot":
        results = load_results()
    else:
        results = run_all()
    write_table(results)
    plot(results, "nodes", "E-nodes (log scale, x = no result)", "nodes.png")
    plot(results, "time_seconds", "Time in seconds (log scale, x = no result)", "time.png")


if __name__ == "__main__":
    main()
    print("Done... Exit.")
