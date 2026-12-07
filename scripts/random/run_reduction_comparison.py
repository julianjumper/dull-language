import subprocess
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

egg_path = Path.home() / "Documents/UniTU/Thesis/egg-rise"
explicit_bool = False
eggrise_mode = "explicit" if explicit_bool else "extraction"
timeout_s: int = 300  # both stop at 240 s

# -1 if the goal was not reached

def extract_enodes_eggrise(text: str) -> int:
    if text.find("Egraph size") == -1: return -1
    if 'Stop reason: Other("Done")' not in text:  # hook stops with done at the goal
        reason = text.split("Stop reason: ")[1].splitlines()[0] if "Stop reason: " in text else "?"
        print(f"  eggrise did NOT reach the goal (stop reason: {reason})")
        return -1
    return int(text.split("Egraph size: ")[1].split("nodes")[0])

def extract_enodes_dull(text: str) -> int:
    if text.find("Dull             ") == -1: return -1
    if "Dull Match:" not in text or "Dull Match:         ✔ MATCH" not in text:
        print("  Dull did NOT reach the goal")
        return -1
    return int(text.split("Dull             | ")[1].split("|")[0])

def run_case_eggrise_return_enodes(case: str) -> int:
    try:
        result = subprocess.run(
            f"cargo run --release -- {case} {eggrise_mode} DeBruijn",
            shell=True,
            cwd=egg_path,
            capture_output=True,
            text=True,
            timeout=timeout_s
        )
        output = result.stdout
        num_enodes = extract_enodes_eggrise(output)
        print(f"Case: {case}, eggrise needed {num_enodes} e-nodes")
        return num_enodes
    except subprocess.TimeoutExpired:
        print(f"Case: {case}, eggrise timeout. Did not find a solution within {timeout_s}s")
        return -1


def run_case_dull_return_enodes(case: str) -> int:
    try:
        result = subprocess.run(
            f"BENCH_MODE=beta_reduction cargo bench --bench runner -- {case}",
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_s
        )
        output = result.stdout
        num_enodes = extract_enodes_dull(output)
        print(f"Case: {case}, Dull needed {num_enodes} e-nodes")
        return num_enodes
    except subprocess.TimeoutExpired:
        print(f"Case: {case}, Dull timeout. Did not find a solution within {timeout_s}s")
        return -1

def generate_plot(cases, eggrise_values, dull_values):
        x = np.arange(len(cases))
        width = 0.35

        fig, ax = plt.subplots(layout='constrained')

        rects1 = ax.bar(x - width/2, eggrise_values, width, label='eggrise')
        rects2 = ax.bar(x + width/2, dull_values, width, label='dull')

        ax.set_ylabel('E-nodes')
        ax.set_title('E-nodes needed per benchmark case')
        ax.set_xticks(x)
        ax.set_xticklabels(cases, rotation=15, ha='right')
        ax.legend(loc='upper left')

        ax.bar_label(rects1, padding=3)
        ax.bar_label(rects2, padding=3)

        plt.show()

def main():
    print(f"Running eggrise with {eggrise_mode}")
    cases = [
            "beta_reduction_identity",
            "beta_reduction_duplicate_arg",
            "beta_reduction_church_two_identity",
            # "beta_reduction_skk_combinator",
            "lambda-compose-many",
            "map-fission-fusion",
            "base-to-scanline"
        ]

    eggrise_results = []
    dull_results = []
    for case in cases:
        enodes_eggrise = run_case_eggrise_return_enodes(case)
        enodes_dull = run_case_dull_return_enodes(case)
        print()
        eggrise_results.append(enodes_eggrise)
        dull_results.append(enodes_dull)
    generate_plot(cases, eggrise_results, dull_results)


if __name__ == "__main__":
    main()
    print("Done... Exit.")

