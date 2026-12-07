# beta reduction case study: egg-rise against three dull programs
#   .venv/bin/python scripts/eval_beta.py run [family ...]   measure, writes results/beta/results.jsonl
#     --keep-baseline keeps the egg-rise records and only measures dull
#   .venv/bin/python scripts/eval_beta.py plot               figures and tables from results.jsonl
#   .venv/bin/python scripts/eval_beta.py loc                lines of code, results/beta/beta_loc.csv
# families: cases, compose, witness
# --quick runs a small subset, results go to results/beta/quick

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from egg_rise_to_dull import translate
from eval_common import LIMITS, PROGRAMS, REPS, RESULTS, ROOT, WARMUP, ResultFile, kept_records, load, run

EGG_RISE = ROOT.parent / "egg-rise"
EGG_RISE_BIN = EGG_RISE / "target/release/egg-rise"
# compile fix and the added inputs, applied to egg-rise at EGG_RISE_COMMIT
EGG_RISE_PATCH = ROOT / "benches/egg-rise/egg-rise.patch"
EGG_RISE_COMMIT = "ff30122"
# egg-rise checks its 240 s only between iterations
EGG_RISE_TIMEOUT = 300
WITNESS_PROGRAMS = ROOT / "results/extraction_incompleteness"

SYSTEMS = ["egg-rise explicit", "egg-rise extraction", "dull explicit", "dull extraction",
           "dull recursive"]
DULL = {
    "dull explicit": PROGRAMS / "beta/explicit.dull",
    "dull extraction": PROGRAMS / "beta/extraction.dull",
    "dull recursive": PROGRAMS / "beta/recursive_core.dull",
}
# witness programs add App(Id, a) => a
WITNESS_DULL = {
    "dull explicit": WITNESS_PROGRAMS / "explicit_id.dull",
    "dull extraction": WITNESS_PROGRAMS / "extraction_id.dull",
    "dull recursive": WITNESS_PROGRAMS / "recursive_id.dull",
    "dull recursive k2": WITNESS_PROGRAMS / "recursive_k2.dull",
    "dull recursive nodes": WITNESS_PROGRAMS / "recursive_nodes.dull",
}
WITNESS_SYSTEMS = SYSTEMS + ["dull recursive k2", "dull recursive nodes"]

# (input, egg-rise name, only beta and eta)
CASES = [
    ("identity", "beta_reduction_identity", True),
    ("duplicate_arg", "beta_reduction_duplicate_arg", True),
    ("church_two_identity", "beta_reduction_church_two_identity", True),
    ("skk_combinator", "beta_reduction_skk_combinator", True),
    ("simple_eta", "simple-eta-reduction", True),
    ("lambda_under", "lambda-under", True),
    ("compose_many", "lambda-compose-many", True),
    ("map_fission_fusion", "map-fission-fusion", False),
    ("base_to_scanline", "base-to-scanline", False),
]
COMPOSE = range(1, 11)
# (input, egg-rise name)
WITNESSES = [
    ("w1", "extraction-incomplete"),
    ("w1b", "extraction-incomplete-w1b"),
    ("w2", "extraction-incomplete-w2"),
    ("w3", "extraction-incomplete-w3"),
]

QUICK = {"compose": [1, 3, 5], "reps": 2, "time": 20}

EXPENSIVE = {"TimeLimit", "NodeLimit", "ProcessTimeout", "Crash"}
# runs longer than this are measured once
SLOW_SECONDS = 30.0


def compose_terms(n):
    """compose(n) in egg-rise syntax"""
    inner = '"%0"'
    for _ in range(1, n):
        inner = f'(app (app "%1" "%0") {inner})'
    start = (f'(app (lam (app (lam {inner}) (lam (app (app add "%0") 1)))) '
             f'(lam (lam (lam (app "%2" (app "%1" "%0"))))))')
    goal = '"%0"'
    for _ in range(n):
        goal = f"(app (app add {goal}) 1)"
    return start, f"(lam {goal})"


def egg_rise(name, mode):
    environment = {k: v for k, v in os.environ.items()
                   if k not in ("EGG_SNAPSHOT", "EGG_ITERS", "EGG_DUMP")}
    begin = time.perf_counter()
    try:
        out = subprocess.run([str(EGG_RISE_BIN), name, mode, "DeBruijn"], cwd=EGG_RISE,
                             capture_output=True, text=True, timeout=EGG_RISE_TIMEOUT,
                             env=environment)
    except subprocess.TimeoutExpired:
        return {"stop_reason": "ProcessTimeout", "goal_found": False, "t_wall": EGG_RISE_TIMEOUT}
    wall = time.perf_counter() - begin
    text = out.stdout
    if "Stop reason: " not in text:
        error = out.stderr.strip().splitlines()[-1:] or ["unknown error"]
        return {"stop_reason": "Crash", "goal_found": False, "error": error[0], "t_wall": wall}

    def field(pattern, convert=float):
        match = re.search(pattern, text)
        return convert(match.group(1)) if match else None

    reason = field(r"Stop reason: (\S+)", str)
    reason = {'Other("Done")': "Done"}.get(reason, reason.split("(")[0])
    return {
        "stop_reason": reason,
        "goal_found": reason == "Done",
        "iterations": field(r"Iterations: (\d+)", int),
        "enodes": field(r"Egraph size: (\d+) nodes", int),
        "eclasses": field(r"nodes, (\d+) classes", int),
        "memo": field(r"classes, (\d+) memo", int),
        "t_total": field(r"Total time: (\S+)"),
        "t_search": field(r"Search:\s+\(\S+\)\s+(\S+)"),
        "t_apply": field(r"Apply:\s+\(\S+\)\s+(\S+)"),
        "t_rebuild": field(r"Rebuild:\s+\(\S+\)\s+(\S+)"),
        "t_wall": wall,
        "start_db": field(r"start \(db\): (.*)", str),
        "goal_db": field(r"goal  \(db\): (.*)", str),
    }


def egg_rise_terms(name):
    record = egg_rise(name, "extraction")
    return record["start_db"], record["goal_db"]


def measure_egg_rise(name, system, warmup, reps, base):
    mode = system.split()[-1]
    probe = egg_rise(name, mode)
    if probe["stop_reason"] in EXPENSIVE or probe["t_wall"] > SLOW_SECONDS:
        return [dict(base, rep=1, **probe)]
    for _ in range(warmup - 1):
        egg_rise(name, mode)
    return [dict(base, rep=rep, **egg_rise(name, mode)) for rep in range(1, reps + 1)]


def measure_dull(program, system, start, goal, warmup, reps, limits, base):
    common = dict(dull=program, goal=goal, input_name=base["input"], size=base["size"],
                  limits=limits)
    records = run("beta", system, start, warmup=0, reps=1, **common)
    probe = records[0]
    if probe["stop_reason"] not in EXPENSIVE and probe.get("t_wall", 0) <= SLOW_SECONDS:
        records = run("beta", system, start, warmup=warmup, reps=reps, **common)
    return [dict(r, family=base["family"], egg_rise_name=base["egg_rise_name"]) for r in records]


def inputs(families, quick=False):
    if "cases" in families:
        for name, egg_name, core in CASES:
            yield "cases", name, None, egg_name, core
    if "compose" in families:
        for n in QUICK["compose"] if quick else COMPOSE:
            yield "compose", f"compose_{n}", n, f"lambda-compose-{n}", True
    if "witness" in families:
        for name, egg_name in WITNESSES:
            yield "witness", name, None, egg_name, True


def patch_egg_rise():
    """Applies the patch unless it is already applied"""
    def git(*arguments):
        return subprocess.run(["git", *arguments], cwd=EGG_RISE, capture_output=True, text=True)

    if not git("rev-parse", "HEAD").stdout.startswith(EGG_RISE_COMMIT):
        print(f"warning: egg-rise is not at {EGG_RISE_COMMIT}, the patch may not apply")
    if git("apply", "--reverse", "--check", str(EGG_RISE_PATCH)).returncode == 0:
        return
    if git("apply", "--check", str(EGG_RISE_PATCH)).returncode != 0:
        sys.exit(f"{EGG_RISE_PATCH.name} does not apply, egg-rise must be a clean checkout of {EGG_RISE_COMMIT}")
    git("apply", str(EGG_RISE_PATCH))


def build():
    subprocess.run(["cargo", "build", "--release", "--bin", "eval"], cwd=ROOT, check=True)
    patch_egg_rise()
    subprocess.run(["cargo", "build", "--release"], cwd=EGG_RISE, check=True)


def measure(families, quick=False, keep_baseline=False):
    build()
    name = "results" if families == FAMILIES else "results_" + "_".join(families)
    kept = kept_records("beta", ("egg-rise explicit", "egg-rise extraction"), name) if keep_baseline else {}
    out = ResultFile("beta", name + "_quick" if quick else name)
    limits = dict(LIMITS["beta"], time=QUICK["time"]) if quick else LIMITS["beta"]
    reps = QUICK["reps"] if quick else REPS
    # probe run is the warm-up
    warmup = max(WARMUP, 1)
    skipped = set()
    for family, name, size, egg_name, core in inputs(families, quick):
        start_db, goal_db = egg_rise_terms(egg_name)
        start, goal = translate(start_db), translate(goal_db)
        if family == "compose":
            # own terms must match egg-rise
            assert (translate(compose_terms(size)[0]), translate(compose_terms(size)[1])) == (start, goal), name
        systems = WITNESS_SYSTEMS if family == "witness" else SYSTEMS
        programs = WITNESS_DULL if family == "witness" else DULL
        for system in systems:
            base = {"case": "beta", "family": family, "input": name, "size": size, "system": system,
                    "egg_rise_name": egg_name}
            if system.startswith("dull recursive") and not core:
                continue
            if (family, system) in skipped:
                out.write([dict(base, rep=1, stop_reason="Skipped")], start=start, goal=goal)
                continue
            if (name, system) in kept:
                records = kept[(name, system)]
            elif system.startswith("egg-rise"):
                records = measure_egg_rise(egg_name, system, warmup, reps, base)
            else:
                records = measure_dull(programs[system], system, start, goal, warmup, reps, limits,
                                       base)
            r = records[0]
            if family == "compose" and r["stop_reason"] in EXPENSIVE:
                skipped.add((family, system))
            out.write(records, start=start, goal=goal)
            print(f"{name:22} {system:22} {r['stop_reason']:15} {str(r.get('enodes')):>9} e-nodes "
                  f"{r.get('t_wall', 0):8.3f} s  found={r.get('goal_found')}  reps={len(records)}",
                  flush=True)


FAMILIES = ["cases", "compose", "witness"]


if __name__ == "__main__":
    arguments = sys.argv[1:]
    quick = "--quick" in arguments
    keep_baseline = "--keep-baseline" in arguments
    arguments = [a for a in arguments if a not in ("--quick", "--keep-baseline")]
    command = arguments[0] if arguments else "run"
    if command == "run":
        measure(arguments[1:] or FAMILIES, quick, keep_baseline)
    elif command == "plot":
        from eval_beta_plot import plot_all
        if quick:
            plot_all(load("beta", "results_quick"), out=RESULTS / "beta" / "quick", thesis=False)
        else:
            plot_all(load("beta"))
    elif command == "loc":
        from eval_beta_plot import lines_of_code
        lines_of_code()
