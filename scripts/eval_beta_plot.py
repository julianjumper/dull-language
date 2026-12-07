# figures and tables of the beta case study, called by eval_beta.py

import re
import subprocess

from eval_common import (PROGRAMS, RESULTS, ROOT, SYSTEM_STYLE, display_name, plain_numbers, plot_style, save_figure,
                         summarise, write_csv)

SYSTEM_ORDER = ["egg-rise explicit", "egg-rise extraction", "dull explicit", "dull extraction",
                "dull recursive"]
WITNESS_ORDER = SYSTEM_ORDER + ["dull recursive k2", "dull recursive nodes"]
DULL_ORDER = ["dull explicit", "dull extraction", "dull recursive"]
LIMIT_STOPS = {"TimeLimit", "NodeLimit", "ProcessTimeout", "Crash"}
OUT = RESULTS / "beta"
# compose sizes shown in the thesis
THESIS_COMPOSE = range(2, 8)


def rows_of(rows, family):
    return [r for r in rows if r.get("family") == family]


def ordered(rows, systems):
    order = {s: i for i, s in enumerate(systems)}
    return sorted(rows, key=lambda r: (r.get("size") or 0, order.get(r["system"], 99)))


def status(r):
    if r is None:
        return "n/a"
    if r.get("goal_found"):
        return "found"
    return r.get("stop_reason", "")


def time_of(r):
    # watchdog records only have the wall time
    return r.get("t_total") if r.get("t_total") is not None else r.get("t_wall")


def find(rows, name, system):
    for r in rows:
        if r["input"] == name and r["system"] == system:
            return r
    return None


def tables(rows):
    columns = ["family", "input", "size", "system", "goal_found", "stop_reason", "iterations",
               "enodes", "eclasses", "t_total", "t_total_min", "t_total_max", "t_search",
               "t_apply", "t_rebuild", "t_wall", "main_evals", "fn_calls", "memo_hits", "results",
               "reps"]
    families = {"cases": 0, "compose": 1, "witness": 2}
    order = {s: i for i, s in enumerate(WITNESS_ORDER)}
    all_rows = sorted(rows, key=lambda r: (families.get(r.get("family"), 9), r.get("size") or 0,
                                           r["input"], order.get(r["system"], 99)))
    write_csv(all_rows, OUT / "beta_all.csv", columns)
    for family in families:
        write_csv([r for r in all_rows if r.get("family") == family], OUT / f"beta_{family}.csv",
                  columns)

    # one row per case, four columns per system
    from eval_beta import CASES
    wide, wide_columns = [], ["input"]
    for system in SYSTEM_ORDER:
        wide_columns += [f"{system} status", f"{system} enodes", f"{system} iterations",
                         f"{system} time"]
    for name, _, _ in CASES:
        row = {"input": name}
        for system in SYSTEM_ORDER:
            r = find(rows_of(rows, "cases"), name, system)
            row[f"{system} status"] = status(r)
            if r is not None and r.get("goal_found"):
                row[f"{system} enodes"] = r.get("enodes")
                row[f"{system} iterations"] = r.get("iterations")
                row[f"{system} time"] = time_of(r)
        wide.append(row)
    write_csv(wide, OUT / "beta_cases_wide.csv", wide_columns)

    # found and e-nodes per witness and system
    from eval_beta import WITNESSES
    wide, wide_columns = [], ["input"]
    for system in WITNESS_ORDER:
        wide_columns += [f"{system} found", f"{system} enodes"]
    for name, _ in WITNESSES:
        row = {"input": name}
        for system in WITNESS_ORDER:
            r = find(rows_of(rows, "witness"), name, system)
            row[f"{system} found"] = "n/a" if r is None else ("yes" if r.get("goal_found") else "no")
            row[f"{system} enodes"] = "" if r is None else r.get("enodes", "")
        wide.append(row)
    write_csv(wide, OUT / "beta_witness_wide.csv", wide_columns)


def mark_top(ax, x, colour, marker):
    """Open marker at the top edge for runs without e-graph size"""
    import matplotlib.transforms as transforms
    if not x:
        return
    blend = transforms.blended_transform_factory(ax.transData, ax.transAxes)
    ax.plot(x, [1.0] * len(x), transform=blend, linestyle="none", marker=marker, markersize=7,
            markerfacecolor="white", color=colour, clip_on=False)


def scaling_plot(ax, rows, value, ylabel, systems):
    groups = {s: [r for r in rows if r["system"] == s] for s in systems}
    for system, group in groups.items():
        group.sort(key=lambda r: r["size"])
        colour, marker = SYSTEM_STYLE[system]
        done = [r for r in group if r.get("goal_found")]
        limit = [r for r in group if not r.get("goal_found") and r.get("stop_reason") != "Skipped"]
        with_value = [r for r in limit if value(r)]
        ax.plot([r["size"] for r in done], [value(r) for r in done], color=colour, marker=marker,
                markersize=5, linewidth=1.5, label=display_name(system))
        # open marker: value at the stop, goal not found
        ax.plot([r["size"] for r in with_value], [value(r) for r in with_value], linestyle="none",
                marker=marker, markersize=7, markerfacecolor="white", color=colour)
        mark_top(ax, [r["size"] for r in limit if not value(r)], colour, marker)
    ax.set_yscale("log")
    plain_numbers(ax.yaxis, None if ylabel.startswith("time") else 0)
    ax.set_ylabel(ylabel)
    ax.set_xticks(sorted({r["size"] for r in rows}))
    ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)


def figure_compose(plt, rows):
    compose = [r for r in rows_of(rows, "compose") if r["size"] in THESIS_COMPOSE]
    for value, ylabel, suffix in ((lambda r: r.get("enodes"), "e-nodes", "enodes"),
                                  (time_of, "time [s]", "time")):
        fig, ax = plt.subplots(figsize=(4.2, 2.6))
        scaling_plot(ax, compose, value, ylabel, SYSTEM_ORDER)
        ax.set_xlabel("n (compose(n))")
        # legend above the axes
        ax.legend(frameon=False, ncol=3, fontsize=7, loc="lower center", bbox_to_anchor=(0.5, 1.0))
        fig.tight_layout()
        save(fig, f"beta_compose_{suffix}")


def figure_calls(plt, rows):
    compose = [r for r in rows_of(rows, "compose") if r["size"] in THESIS_COMPOSE]
    fig, ax = plt.subplots(figsize=(4.0, 2.6))
    scaling_plot(ax, compose, lambda r: r.get("fn_calls"), "interpreter calls", DULL_ORDER)
    ax.set_xlabel("n (compose(n))")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    save(fig, "beta_compose_calls")


# lines of code without blank lines and comments, egg-rise at its git HEAD
EGG_RISE = ROOT.parent / "egg-rise"


def code_lines(text):
    return sum(1 for line in text.splitlines()
               if line.strip() and not line.strip().startswith("//"))


def block(text, start):
    """Text from the first line matching start to its closing bracket"""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.search(start, line):
            depth, seen = 0, False
            for j in range(i, len(lines)):
                for ch in lines[j].split("//")[0]:
                    if ch in "{[(":
                        depth, seen = depth + 1, True
                    elif ch in "}])":
                        depth -= 1
                if seen and depth == 0:
                    return "\n".join(lines[i:j + 1])
    raise ValueError(f"no block for {start}")


def egg_rise_file(name):
    return subprocess.run(["git", "show", f"HEAD:src/{name}"], cwd=EGG_RISE, capture_output=True,
                          text=True, check=True).stdout


def rust_items(text, items):
    parts = {}
    for item in items:
        kind, name = item.split(" ", 1)
        if kind == "impl":
            pattern = rf"^impl(<[^>]*>)? Applier.* for {re.escape(name)}\b"
        elif kind == "struct":
            pattern = rf"^(pub )?struct {re.escape(name)}\b"
        else:
            pattern = rf"^(pub )?fn {re.escape(name)}\b"
        parts[item] = code_lines(block(text, pattern))
    return parts


def rewrites(text, vector, names):
    body = block(text, rf"let {vector} = vec!")
    return {f"rewrite {n}": code_lines(block(body, rf'rewrite!\("{re.escape(n)}"')) for n in names}


def dull_functions(path, names=None, skip=()):
    text = path.read_text()
    found = re.findall(r"^fn (\w+)\(", text, flags=re.M)
    names = [n for n in (names or found) if n not in skip]
    return {f"fn {n}": code_lines(block(text, rf"^fn {n}\(")) for n in names}


def lines_of_code():
    dbrules = egg_rise_file("dbrules.rs")
    dbrise = egg_rise_file("dbrise.rs")
    substitute = egg_rise_file("dbsubstitute.rs").split("#[cfg(test)]")[0]
    analysis = rust_items(dbrise, ["struct DBData"])
    analysis["impl Analysis for DBRiseAnalysis"] = code_lines(block(dbrise, r"^impl Analysis<DBRise>"))
    side_condition = rust_items(dbrules, ["fn contains_ident", "fn neg"])

    extraction_rust = {"dbsubstitute.rs (without tests)": code_lines(substitute)}
    extraction_rust |= rust_items(dbrise, ["fn add", "fn add_expr"])
    extraction_rust |= rust_items(dbrules, ["struct BetaExtractApplier", "impl BetaExtractApplier",
                                            "fn with_shifted_up", "fn with_shifted_down",
                                            "struct Shifted", "impl Shifted"])
    extraction_rust |= rewrites(dbrules, "extraction_substitution", ["beta", "eta"])
    extraction_rust |= side_condition | analysis

    explicit_rust = rust_items(dbrules, ["struct NumberShiftApplier", "impl NumberShiftApplier",
                                         "struct SigVarConstApplier", "impl SigVarConstApplier",
                                         "struct PhiVarConstApplier", "impl PhiVarConstApplier"])
    explicit_rust |= rewrites(dbrules, "explicit_substitution",
                              ["beta", "eta", "sig-lam", "sig-app", "sig-var-const", "phi-lam",
                               "phi-app", "phi-var-const"])
    explicit_rust |= side_condition | analysis

    domain = ("main", "map_rules", "scanline_rules")
    beta = PROGRAMS / "beta"
    systems = [
        ("extraction", "egg-rise (Rust)", extraction_rust),
        ("extraction", "dull extraction", dull_functions(beta / "extraction.dull", skip=domain)),
        ("extraction", "dull recursive", dull_functions(beta / "recursive_core.dull")),
        ("explicit", "egg-rise (Rust)", explicit_rust),
        ("explicit", "dull explicit", dull_functions(beta / "explicit.dull", skip=domain)),
    ]
    summary = [{"substitution": v, "system": s, "lines": sum(p.values()), "parts": len(p)}
               for v, s, p in systems]
    parts = [{"substitution": v, "system": s, "part": k, "lines": n}
             for v, s, p in systems for k, n in p.items()]
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(summary, OUT / "beta_loc.csv", ["substitution", "system", "lines", "parts"])
    write_csv(parts, OUT / "beta_loc_parts.csv", ["substitution", "system", "part", "lines"])
    for row in summary:
        print(f"{row['substitution']:11} {row['system']:18} {row['lines']:4} lines")


FIGURE_DIR = None


def save(fig, name):
    save_figure(fig, name, FIGURE_DIR)


def plot_all(records, out=None, thesis=True):
    global OUT, FIGURE_DIR
    if out is not None:
        OUT = out
    FIGURE_DIR = None if thesis else OUT
    OUT.mkdir(parents=True, exist_ok=True)
    plt = plot_style()
    records = [r for r in records if r.get("stop_reason") != "Skipped"]
    rows = summarise(records, keys=("input", "system"))
    figure_compose(plt, rows)
    figure_calls(plt, rows)
    tables(rows)
