# loop tiling case study: dull against unguided egg and elevate
#   .venv/bin/python scripts/eval_tiling.py run       dull and egg, writes results/tiling/results.jsonl
#     --keep-baseline keeps the egg records and only measures dull
#   .venv/bin/python scripts/eval_tiling.py elevate   elevate on the test cases and variants via sbt
#   .venv/bin/python scripts/eval_tiling.py plot      tables, figure and line count

import json
import os
import re
import shutil
import subprocess
import sys

import oracle
from eval_beta_plot import block, code_lines
from eval_common import (PROGRAMS, REPS, RESULTS, ROOT, RULES, SYSTEM_STYLE, WARMUP, ResultFile, kept_records,
                         load, plot_style, run, save_figure, summarise, write_csv)

OUT = RESULTS / "tiling"
TILE = "32"
DULL = PROGRAMS / "tiling.dull"
SHINE = ROOT / "benches/elevate/shine"
# copied into shine before sbt runs it
ELEVATE_TEST = ROOT / "benches/elevate/tilingEvaluation.scala"
JAVA_HOME = os.environ.get("JAVA_HOME_17",
                           "/Users/julian/Library/Java/JavaVirtualMachines/openjdk-17.0.2/Contents/Home")
LIMIT_STOPS = {"TimeLimit": "time limit", "NodeLimit": "node limit", "IterationLimit": "iteration limit",
               "ProcessTimeout": "time limit", "Crash": "crash"}
SLOW_SECONDS = 30.0
ROBUST_DIMS = [2, 3]
VARIANTS = {
    "base": ("the map nest itself (control row)", lambda nest: nest),
    "transpose_pair": ("T o T in front of the map nest", lambda nest: ["O", "T", ["O", "T", nest]]),
    "identity_map": ("(Map Id) in front of the map nest", lambda nest: ["O", ["Map", "Id"], nest]),
    "grouping": ("(T o T) as one group in front of the map nest", lambda nest: ["O", ["O", "T", "T"], nest]),
    "fission": ("nest of g after nest of f, target is the tiled nest of (g o f)",
                lambda nest: ["O", oracle.maps(oracle.map_depth(nest), "g"), nest]),
}
# system label -> (system, extra rules)
SYSTEMS = {
    "elevate": ("elevate", "no"), "elevate + normalise": ("elevate", "yes"),
    "elevate + fix": ("elevate", "yes, changed tileNDList"),
    "egg": ("egg", "no"), "egg + rules": ("egg", "yes"),
    "dull": ("dull", "no"), "dull + rules": ("dull", "yes"),
}


# sized encoding for the unguided egg rules

def sized(term, sizes):
    """Sized term and the sizes of its result"""
    if term in ("f", "g"):
        return term, []
    if term == "Id":
        return term, sizes
    if term == "J":
        return "J", [["Mul", sizes[0], sizes[1]]] + sizes[2:]
    if term == "T":
        return "T", [sizes[1], sizes[0]] + sizes[2:]
    if term[0] == "Split":
        k = f"N{term[1]}"
        assert sizes[0][0] == "Mul" and sizes[0][2] == k, f"split {k} of {sizes[0]}"
        return ["S", k], [sizes[0][1], k] + sizes[1:]
    if term[0] == "Map":
        inner, rest = sized(term[1], sizes[1:])
        return ["M", sizes[0], inner], [sizes[0]] + rest
    second, middle = sized(term[2], sizes)
    first, result = sized(term[1], middle)
    return ["O", first, second], result


def egg_terms(prog, goal, d, dims):
    sizes = [["Mul", f"n{i}", f"N{TILE}"] if i <= d else f"n{i}" for i in range(1, dims + 1)]
    return oracle.show(sized(prog, sizes)[0]), oracle.show(sized(goal, sizes)[0])


# checks

def canonical(term):
    """Normal form with full map fission and right nested composition"""
    if isinstance(term, str):
        return term
    if term[0] == "O":
        return compose(stages(canonical(term[1])) + stages(canonical(term[2])))
    if term[0] == "Map":
        return compose([["Map", s] for s in stages(canonical(term[1]))])
    return [canonical(t) for t in term]


def stages(term):
    if isinstance(term, list) and term[0] == "O":
        return stages(term[1]) + stages(term[2])
    return [] if term == "Id" else [term]


def compose(parts):
    if not parts:
        return "Id"
    result = parts[-1]
    for part in reversed(parts[:-1]):
        result = ["O", part, result]
    return result


def check(out, prog, goal, exact):
    """Oracle verdict and whether the output equals the goal"""
    if not out:
        return {"check": None, "matches_gold": False}
    if "TileND" in out:
        return {"check": "no_result", "matches_gold": False}
    verdict = oracle.check_pointfree(prog, out, dim=4, tile=2)
    verdict = "ok" if verdict == "EQUAL" else verdict
    gold = out == goal if exact else canonical(oracle.parse(out)) == canonical(oracle.parse(goal))
    return {"check": verdict, "matches_gold": gold and verdict == "ok"}


# measuring

def measure(system, start, **options):
    """Slow runs and runs that hit a limit are measured once"""
    probe = run("tiling", system, start, warmup=0, reps=1, **options)
    r = probe[0]
    if r["stop_reason"] in LIMIT_STOPS or r.get("t_wall", 0) > SLOW_SECONDS:
        records = probe
    else:
        records = run("tiling", system, start, warmup=max(WARMUP, 1), reps=REPS, **options)
    print(f"{options['input_name']:22} {system:14} {r['stop_reason']:12} {r.get('enodes')} e-nodes", flush=True)
    return records


# egg records kept with --keep-baseline
KEPT = {}


def run_egg(out, system, rules, prog, goal, d, dims, name, base):
    if (name, system) in KEPT:
        out.write(KEPT[(name, system)])
        return
    egg_start, egg_goal = egg_terms(prog, goal, d, dims)
    records = measure(system, egg_start, rules=rules, goal=egg_goal, input_name=name, size=d,
                      cost="ast-size")
    out.write([dict(r, **base, egg_goal=egg_goal, matches_gold=bool(r.get("goal_found"))) for r in records])


def robust_inputs():
    for d in ROBUST_DIMS:
        for variant, (_, build) in VARIANTS.items():
            core = ["O", "g", "f"] if variant == "fission" else "f"
            post, middle, pre = oracle.tile_reference([TILE] * d, oracle.maps(d, core))
            yield variant, d, build(oracle.maps(d, "f")), oracle.chain(post + [middle] + pre)


def measure_all():
    subprocess.run(["cargo", "build", "--release", "--bin", "eval"], cwd=ROOT, check=True)
    if "--keep-baseline" in sys.argv:
        KEPT.update(kept_records("tiling", ("egg", "egg + rules")))
    out = ResultFile("tiling")
    for case in oracle.tiling_cases(TILE):
        prog, goal = oracle.strip_trigger(oracle.parse(case["start"])), case["goal"]
        base = {"family": "cases", "d": case["d"], "dims": case["dims"], "goal": goal}
        records = measure("dull", case["start"], dull=DULL, goal=goal, input_name=case["case"], size=case["d"])
        out.write([dict(r, **base, **check(r.get("extracted"), oracle.show(prog), goal, exact=True))
                   for r in records])
        run_egg(out, "egg", RULES / "tiling_unguided.rules", prog, oracle.parse(goal), case["d"],
                case["dims"], case["case"], base)
    for variant, d, prog, goal in robust_inputs():
        name = f"{variant}_{d}d"
        start = oracle.show(["TileND", oracle.cons_list([TILE] * d), prog])
        base = {"family": "robust", "variant": variant, "d": d, "dims": d, "goal": oracle.show(goal)}
        for system, rules in (("dull", None), ("dull + rules", RULES / "tiling_normalise.rules")):
            records = measure(system, start, dull=DULL, rules=rules, input_name=name, size=d)
            out.write([dict(r, **base, **check(r.get("extracted"), oracle.show(prog), oracle.show(goal), exact=False))
                       for r in records])
        for system, rules in (("egg", "tiling_unguided.rules"), ("egg + rules", "tiling_unguided_normalise.rules")):
            run_egg(out, system, RULES / rules, prog, goal, d, d, name, base)


def run_elevate():
    shutil.copy(ELEVATE_TEST, SHINE / "src/test/scala/rise/elevate" / ELEVATE_TEST.name)
    environment = dict(os.environ, ROBUST_DIMS=",".join(map(str, ROBUST_DIMS)), TILE=TILE)
    out = subprocess.run(["sbt", "-batch", "-java-home", JAVA_HOME, "testOnly rise.elevate.tilingEvaluation"],
                         cwd=SHINE, capture_output=True, text=True, env=environment)
    lines = [line[len("ROBUST "):] for line in out.stdout.splitlines() if line.startswith("ROBUST ")]
    case_lines = [line[len("CASE "):] for line in out.stdout.splitlines() if line.startswith("CASE ")]
    if not lines or not case_lines:
        sys.exit(out.stdout[-3000:] + out.stderr[-3000:])
    goals = {case["case"]: case for case in oracle.tiling_cases(TILE)}
    with (RESULTS / "elevate.jsonl").open("w") as f:
        for line in case_lines:
            r = json.loads(line)
            case = goals[r["case"]]
            prog = oracle.show(oracle.strip_trigger(oracle.parse(case["start"])))
            record = dict(r, suite="tiling", engine="elevate",
                          **check(r["output"] or None, prog, case["goal"], exact=True))
            f.write(json.dumps(record) + "\n")
            print(f"{r['case']:20} elevate gold={record['matches_gold']} {r['time_warm_median_ms']:.3f} ms")
    inputs = {(v, d): (prog, goal) for v, d, prog, goal in robust_inputs()}
    records = []
    for line in lines:
        r = json.loads(line)
        prog, goal = inputs[(r["variant"], r["dims"])]
        system = {"plain": "elevate", "normalise": "elevate + normalise", "fixed": "elevate + fix"}[r["mode"]]
        record = dict(r, family="robust", input=f"{r['variant']}_{r['dims']}d", d=r["dims"], system=system,
                      extracted=r["output"] or None, goal=oracle.show(goal))
        record.update(check(record["extracted"], oracle.show(prog), record["goal"], exact=False))
        records.append(record)
        print(f"{record['input']:20} {system:20} gold={record['matches_gold']} check={record['check']}")
    ResultFile("tiling", "elevate_robust").write(records)


# tables

def find(rows, name, system):
    return next((r for r in rows if r["input"] == name and r["system"] == system), None)


def time_ms(r):
    seconds = r.get("t_total") if r.get("t_total") is not None else r.get("t_wall")
    return "" if seconds is None else round(seconds * 1000, 3)


def result_of(r):
    if r.get("matches_gold"):
        return "tiled"
    if r["system"].startswith("elevate"):
        return "not fully tiled" if r.get("success") else "strategy fails"
    if r.get("stop_reason") in LIMIT_STOPS:
        return LIMIT_STOPS[r["stop_reason"]]
    if r.get("check") == "no_result":
        return "no result"
    return "not fully tiled" if r.get("check") == "ok" else "wrong result"


def note_of(r):
    system, result = r["system"], result_of(r)
    if system.startswith("egg"):
        if result == "tiled":
            return "goal term is in the root e-class (egg does not extract it)"
        if r["input"] == "tile4d_on_4d":
            return "stopped at the node limit after 7 iterations with fewer e-nodes than the limit"
        return "e-nodes at the stop; egg checks the limit only between iterations"
    if system.startswith("dull"):
        if result == "no result":
            return "the child of TileND is no map nest, so tileND does not match and TileND is extracted"
        if r["family"] == "cases":
            return "extracted term is identical to Elevate's goal"
        return "extracted term equals the goal (after map fission)"
    if system == "elevate + fix":
        return "changed copy of tileNDList: RNF only fissions a map when the intermediate value is an array"
    if result == "strategy fails":
        return "tileNDList fails on the input"
    if r.get("variant") == "fission":
        return ("only the nest of g is tiled, the nest of f stays untiled" if system == "elevate"
                else "f is split but stays in front of the interchange transposes")
    return ""


COLUMNS = ["system", "result", "enodes", "iterations", "time_ms", "note", "goal", "output"]


def row_of(r):
    elevate = r["system"].startswith("elevate")
    return {"system": SYSTEMS[r["system"]][0], "extra_rules": SYSTEMS[r["system"]][1],
            "result": result_of(r), "enodes": "" if elevate else r.get("enodes", ""),
            "iterations": "" if elevate else r.get("iterations", ""),
            "time_ms": round(r["time_warm_median_ms"], 3) if elevate else time_ms(r), "note": note_of(r),
            "goal": r["goal"], "output": r.get("egg_goal", "") if r["system"].startswith("egg") and
            r.get("goal_found") else "" if r["system"].startswith("egg") else r.get("extracted") or ""}


def tables(rows, robust_elevate):
    elevate = {r["case"]: r for r in map(json.loads, (RESULTS / "elevate.jsonl").read_text().splitlines())
               if r["suite"] == "tiling"}
    cases = []
    for case in oracle.tiling_cases(TILE):
        name = case["case"]
        base = {"case": name, "d": case["d"], "dims": case["dims"],
                "input": oracle.show(oracle.strip_trigger(oracle.parse(case["start"])))}
        e = elevate[name]
        cases.append(dict(base, system="elevate", result="tiled" if e["matches_gold"] else "wrong result",
                          time_ms=round(e["time_warm_median_ms"], 3), goal=case["goal"],
                          note="output equals Elevate's own test oracle; JVM, warm median of 20 runs"))
        cases += [dict(base, **row_of(find(rows, name, system))) for system in ("egg", "dull")]
    write_csv(cases, OUT / "tiling_cases.csv", ["case", "d", "dims", "input"] + COLUMNS)

    order = {s: i for i, s in enumerate(SYSTEMS)}
    robust = sorted([r for r in rows if r.get("family") == "robust"] + robust_elevate,
                    key=lambda r: (r["d"], list(VARIANTS).index(r["variant"]), order[r["system"]]))
    robust = [dict(variant=r["variant"], description=VARIANTS[r["variant"]][0], d=r["d"],
                   input=oracle.show(VARIANTS[r["variant"]][1](oracle.maps(r["d"], "f"))), **row_of(r))
              for r in robust]
    write_csv(robust, OUT / "tiling_robust.csv",
              ["variant", "description", "d", "input", "system", "extra_rules"] + COLUMNS[1:])


def figure_enodes(rows):
    """E-nodes per tiled dimension, open marker means no result"""
    plt = plot_style()
    fig, ax = plt.subplots(figsize=(4.2, 2.8))
    for system, label in (("egg", "egg unguided"), ("dull", "Dull")):
        colour, marker = SYSTEM_STYLE[system]
        points = [(d, find(rows, f"tile{d}d_on_{d}d", system)) for d in range(1, 5)]
        done = [(d, r["enodes"]) for d, r in points if r["matches_gold"]]
        stopped = [(d, r["enodes"]) for d, r in points if not r["matches_gold"]]
        ax.plot(*zip(*done), color=colour, marker=marker, markersize=5, linewidth=1.5, label=label)
        if stopped:
            ax.plot(*zip(done[-1], stopped[0]), color=colour, linewidth=1.0, linestyle="--")
            ax.plot(*zip(*stopped), linestyle="none", marker=marker, markersize=7, markerfacecolor="white",
                    color=colour)
    ax.plot([], [], linestyle="none", marker="o", markersize=6, markerfacecolor="white", color="#555555",
            label="no result (size at the stop)")
    ax.set_yscale("log")
    ax.set_xticks(range(1, 5))
    ax.set_xlabel("tiled dimensions d")
    ax.set_ylabel("e-nodes")
    ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)
    ax.legend(frameon=False, fontsize=8, loc="center right")
    fig.tight_layout()
    save_figure(fig, "tiling_enodes_dimension")


# lines of code without blank lines and comments

def scala_def(text, name):
    """Scala definition up to the next line with the same indentation"""
    lines = text.splitlines()
    pattern = re.compile(rf"^\s*(@\w+\s+)?def\s+{re.escape(name)}[\s(:\[]")
    start = next(i for i, line in enumerate(lines) if pattern.match(line))
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = start + 1
    while end < len(lines):
        stripped = lines[end].strip()
        if stripped and len(lines[end]) - len(lines[end].lstrip()) <= indent and not stripped.startswith(("}", ")")):
            break
        end += 1
    return "\n".join(lines[start:end])


ELEVATE_PARTS = [
    ("strategy", "src/main/scala/rise/elevate/strategies/tiling.scala",
     ["tileNDList", "interchange", "shiftDimRec", "loopInterchange", "loopInterchangeAtLevel"]),
    ("rules", "src/main/scala/rise/elevate/rules/algorithmic.scala",
     ["splitJoin", "`*f -> S >> **f >> J`", "idAfter", "createTransposePair", "mapLastFission"]),
    ("rules", "src/main/scala/rise/elevate/rules/movement.scala",
     ["mapMapFBeforeTranspose", "`**f >> T -> T >> **f`"]),
    ("traversal", "src/main/scala/rise/elevate/strategies/traversal.scala", ["fmap", "moveTowardsArgument"]),
    ("normal forms", "src/main/scala/rise/elevate/strategies/normalForm.scala", ["BENF", "DFNF", "RNF"]),
    ("fission fix (new)", ELEVATE_TEST, ["mapLastFissionArrays", "RNFKeepCore"]),
    ("fission fix (copied)", ELEVATE_TEST,
     ["tileNDListKeepCore", "interchangeKeepCore", "shiftDimRecKeepCore", "loopInterchangeAtLevelKeepCore"]),
]


def lines_of_code():
    parts = [{"system": "elevate", "group": group, "part": name,
              "lines": code_lines(scala_def((SHINE / path).read_text(), name))}
             for group, path, names in ELEVATE_PARTS for name in names]
    text = DULL.read_text()
    for name in re.findall(r"^fn (\w+)\(", text, flags=re.M):
        group = ("cost" if name == "cost" else "list helpers" if name in ("head", "tail", "append", "reverse")
                 else "program")
        parts.append({"system": "dull", "group": group, "part": name,
                      "lines": code_lines(block(text, rf"^fn {name}\("))})
    write_csv(parts, OUT / "tiling_loc.csv", ["system", "group", "part", "lines"])


def plot():
    rows = summarise(load("tiling"), keys=("input", "system"))
    tables(rows, load("tiling", "elevate_robust"))
    figure_enodes(rows)
    lines_of_code()


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    {"run": measure_all, "elevate": run_elevate, "plot": plot}.get(command, lambda: sys.exit(__doc__))()
