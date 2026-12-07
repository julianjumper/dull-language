# cnf case study: egg and three dull programs
#   .venv/bin/python scripts/eval_cnf.py run [family ...]   measure, writes results/cnf/results.jsonl
#   .venv/bin/python scripts/eval_cnf.py rerun              measure ProcessTimeout and Crash records again
#   .venv/bin/python scripts/eval_cnf.py plot               figures and tables from results.jsonl
#   --quick runs a small subset, results go to results/cnf/quick

import sys

from cnf_logic import HAND, check, check_dist, dist, neg_depth, parse, random_formula, size
from eval_common import LIMITS, PROGRAMS, REPS, RESULTS, RULES, ResultFile, build, load, run

SYSTEMS = [
    ("egg", {"rules": RULES / "cnf.rules"}),
    ("dull flat", {"dull": PROGRAMS / "cnf_flat.dull"}),
    ("dull rec-demorgan", {"dull": PROGRAMS / "cnf_rec_demorgan.dull"}),
    ("dull strategy", {"dull": PROGRAMS / "cnf.dull"}),
]

RANDOM_SIZES = [10, 20, 40, 80]
RANDOM_SEEDS = [1]

# smaller sizes and shorter limits for --quick
QUICK = {
    "neg_depth": [2, 4, 8, 12],
    "dist": [2, 4, 6, 8],
    "random_sizes": [10, 40, 80],
    "random_seeds": range(3),
    "reps": 3,
    "time": 20,
}

# runs with these stop reasons are not repeated
EXPENSIVE = {"TimeLimit", "NodeLimit", "ProcessTimeout", "Crash"}
# runs longer than this are measured once
SLOW_SECONDS = 2.0


def inputs(families, quick=False):
    if "hand" in families:
        for name, term in HAND:
            yield "hand", name, size(parse(term)), term
    if "neg_depth" in families:
        for d in QUICK["neg_depth"] if quick else range(1, 13):
            yield "neg_depth", f"neg_depth_{d}", d, neg_depth(d)
    if "dist" in families:
        for n in QUICK["dist"] if quick else range(1, 13):
            yield "dist", f"dist_{n}", n, dist(n)
    if "random" in families:
        for nodes in QUICK["random_sizes"] if quick else RANDOM_SIZES:
            for seed in QUICK["random_seeds"] if quick else RANDOM_SEEDS:
                yield "random", f"random_{nodes}_{seed}", nodes, random_formula(nodes, seed)


def measure(families, quick=False):
    build()
    name = "results" if families == FAMILIES else "results_" + "_".join(families)
    out = ResultFile("cnf", name + "_quick" if quick else name)
    limits = dict(LIMITS["cnf"], time=QUICK["time"]) if quick else LIMITS["cnf"]
    reps = QUICK["reps"] if quick else REPS
    skipped = set()
    for family, name, input_size, term in inputs(families, quick):
        for system, config in SYSTEMS:
            # flat only on the hand-written cases and dist_3
            if system == "dull flat" and family != "hand" and name != "dist_3":
                continue
            if (family, system) in skipped:
                out.write([{"case": "cnf", "input": name, "size": input_size, "system": system,
                            "rep": 1, "stop_reason": "Skipped"}], family=family, start=term)
                continue
            common = dict(input_name=name, size=input_size, cost="cnf", trace=True, limits=limits,
                          **config)
            records = run("cnf", system, term, warmup=0, reps=1, **common)
            probe = records[0]
            slow = probe.get("t_wall", 0) > SLOW_SECONDS
            if probe["stop_reason"] not in EXPENSIVE and not slow:
                records = run("cnf", system, term, reps=reps, **common)
            elif (family in ("neg_depth", "dist") and probe["stop_reason"] in EXPENSIVE
                  and probe.get("first_cnf_iteration") is None):
                skipped.add((family, system))
            for record in records:
                if "extracted" not in record:
                    record["check"] = None
                elif family == "dist":
                    # truth table too large from n = 11 on
                    record["check"] = check_dist(input_size, record["extracted"])
                else:
                    record["check"] = check(term, record["extracted"])
            out.write(records, family=family, start=term)
            r = records[0]
            print(f"{name:32} {system:18} {r['stop_reason']:15} {str(r.get('enodes')):>8} e-nodes "
                  f"{r.get('t_wall', 0):8.3f} s  {r['check']}", flush=True)


FAMILIES = ["hand", "neg_depth", "dist", "random"]


def rerun(stop_reasons=("ProcessTimeout", "Crash")):
    """Measures records with the given stop reasons again"""
    import json
    from eval_common import RESULTS
    path = RESULTS / "cnf" / "results.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    configs = dict(SYSTEMS)
    updated = []
    for record in records:
        if record.get("stop_reason") not in stop_reasons:
            updated.append(record)
            continue
        term = record["start"]
        new = run("cnf", record["system"], term, warmup=0, reps=1, input_name=record["input"],
                  size=record["size"], cost="cnf", trace=True, **configs[record["system"]])
        for r in new:
            r["check"] = check(term, r["extracted"]) if "extracted" in r else None
            r.update(family=record["family"], start=term)
            print(f"{r['input']:32} {r['system']:18} {r['stop_reason']:15} {r.get('enodes')} e-nodes "
                  f"{r.get('t_wall', 0):.3f} s  {r['check']}", flush=True)
        updated.extend(new)
    path.write_text("".join(json.dumps(r) + "\n" for r in updated))


if __name__ == "__main__":
    arguments = sys.argv[1:]
    quick = "--quick" in arguments
    arguments = [a for a in arguments if a != "--quick"]
    command = arguments[0] if arguments else "run"
    if command == "run":
        measure(arguments[1:] or FAMILIES, quick)
    elif command == "rerun":
        build()
        rerun()
    elif command == "plot":
        from eval_cnf_plot import plot_all
        if quick:
            plot_all(load("cnf", "results_quick"), out=RESULTS / "cnf" / "quick", thesis=False)
        else:
            plot_all(load("cnf"))
