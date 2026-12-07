# figures and tables of the cnf case study, called by eval_cnf.py plot

from cnf_logic import HAND
from eval_common import (LIMITS, RESULTS, SYSTEM_STYLE, display_name, node_limit_line, plain_numbers,
                         plot_style, save_figure, summarise, write_csv)

SYSTEM_ORDER = ["egg", "dull flat", "dull rec-demorgan", "dull strategy"]
NODE_LIMIT = LIMITS["cnf"]["nodes"]
LIMIT_STOPS = {"TimeLimit", "NodeLimit", "ProcessTimeout", "Crash"}
OUT = RESULTS / "cnf"


def rows_of(rows, family):
    return [r for r in rows if r.get("family") == family]


def by_system(rows):
    groups = {s: [] for s in SYSTEM_ORDER}
    # skip systems that are no longer evaluated
    for r in rows:
        if r["system"] in groups:
            groups[r["system"]].append(r)
    for g in groups.values():
        g.sort(key=lambda r: r["size"])
    return groups


# open marker: node limit, half filled: time limit
LIMIT_KIND = {"NodeLimit": "node limit", "TimeLimit": "time limit", "ProcessTimeout": "time limit",
              "Crash": "crash"}
LIMIT_ORDER = ["node limit", "time limit", "crash"]


def limit_kind(r):
    return LIMIT_KIND.get(r.get("stop_reason"))


def limit_style(kind, colour, marker):
    if kind == "node limit":
        return {"marker": marker, "color": colour, "markerfacecolor": "white"}
    if kind == "time limit":
        return {"marker": marker, "color": colour, "fillstyle": "left", "markerfacecoloralt": "white"}
    return {"marker": "x", "color": colour}


def plot_limits(ax, xs, ys, kinds, colour, marker, markersize=7):
    """Markers for runs stopped at a limit, returns the drawn kinds"""
    drawn = set()
    for kind in LIMIT_ORDER:
        points = [(x, y) for x, y, k in zip(xs, ys, kinds) if k == kind]
        if points:
            ax.plot([p[0] for p in points], [p[1] for p in points], linestyle="none",
                    markersize=markersize, zorder=3, **limit_style(kind, colour, marker))
            drawn.add(kind)
    return drawn


def limit_legend(ax, kinds, suffix=""):
    """Legend entries for the drawn limit kinds"""
    for kind in LIMIT_ORDER:
        if kind in kinds:
            label = "crash" if kind == "crash" else f"stopped at {kind}{suffix}"
            ax.plot([], [], linestyle="none", markersize=6, label=label,
                    **limit_style(kind, "#444444", "o"))


def limit_line(ax, kinds, field="enodes"):
    """Node limit as a line on e-node axes"""
    if field == "enodes" and "node limit" in kinds:
        node_limit_line(ax, NODE_LIMIT)
        return kinds - {"node limit"}
    return kinds


def first_cnf_value(r, field):
    """E-nodes or time at the first cnf, None without cnf"""
    first = r.get("first_cnf_iteration")
    if first is None:
        return None
    if field == "enodes":
        trace = r.get("trace_enodes") or []
        return trace[first] if first < len(trace) else None
    return r.get("first_cnf_time")


def scaling_plot(ax, rows, field, ylabel, at_first_cnf=False):
    """Value per formula size, with at_first_cnf the value at the first cnf"""
    kinds = set()
    for system, group in by_system(rows).items():
        # single points are no line
        if len({r["size"] for r in group}) < 2:
            continue
        colour, marker = SYSTEM_STYLE[system]
        if at_first_cnf:
            line = [(r["size"], first_cnf_value(r, field)) for r in group]
            line = [p for p in line if p[1] is not None]
            stop_field = "enodes" if field == "enodes" else "t_total"
            limit = [r for r in group if limit_kind(r) and first_cnf_value(r, field) is None
                     and r.get(stop_field) is not None]
            limit_values = [r[stop_field] for r in limit]
        else:
            line = [(r["size"], r[field]) for r in group
                    if not limit_kind(r) and r.get("stop_reason") != "Skipped"]
            limit = [r for r in group if limit_kind(r) and r.get(field) is not None]
            limit_values = [r[field] for r in limit]
        ax.plot([p[0] for p in line], [p[1] for p in line], color=colour, marker=marker,
                markersize=5, linewidth=1.5, label=display_name(system))
        kinds |= plot_limits(ax, [r["size"] for r in limit], limit_values,
                             [limit_kind(r) for r in limit], colour, marker)
    ax.set_yscale("linear")
    ax.set_ylabel(ylabel)
    ax.set_xticks(sorted({r["size"] for r in rows}))
    plain_numbers(ax.yaxis, 0 if field == "enodes" else None)
    ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)
    return kinds


def plot_trace(ax, record, system, linestyle="-", label=True):
    """E-nodes per iteration, limit marker on the last point"""
    trace = record["trace_enodes"]
    colour, marker = SYSTEM_STYLE[system]
    ax.plot(range(len(trace)), trace, color=colour, linestyle=linestyle, linewidth=1.5, marker=marker,
            markersize=3, label=display_name(system) if label else None)
    kind = limit_kind(record)
    if kind:
        return plot_limits(ax, [len(trace) - 1], [trace[-1]], [kind], colour, marker, markersize=8)
    return set()


def figure_trace(plt, rows):
    """E-nodes per iteration of egg and Dull non-recursive"""
    for name in ["dist_3"]:
        fig, ax = plt.subplots(figsize=(4.2, 2.6))
        kinds = set()
        # same trace as egg, dashed to keep both visible
        for system, line in (("egg", "-"), ("dull flat", "--")):
            match = [r for r in rows if r["input"] == name and r["system"] == system and "trace_enodes" in r]
            if match:
                kinds |= plot_trace(ax, match[0], system, line)
        kinds = limit_line(ax, kinds)
        limit_legend(ax, kinds)
        ax.set_xlabel("iteration")
        ax.set_ylabel("e-nodes")
        plain_numbers(ax.yaxis)
        ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)
        ax.legend(frameon=False)
        fig.tight_layout()
        save(fig, f"cnf_trace_{name}")


def figure_trace_all(plt, rows, name="random_80_1"):
    """E-nodes per iteration of all systems, star at the first cnf"""
    fig, ax = plt.subplots(figsize=(4.2, 2.8))
    kinds = set()
    for system in SYSTEM_ORDER:
        match = [r for r in rows if r["input"] == name and r["system"] == system and "trace_enodes" in r]
        if not match:
            continue
        kinds |= plot_trace(ax, match[0], system, "--" if system == "dull flat" else "-")
        trace = match[0]["trace_enodes"]
        first = match[0].get("first_cnf_iteration")
        if first is not None and first < len(trace):
            ax.plot([first], [trace[first]], linestyle="none", marker="*", markersize=11, zorder=4,
                    color=SYSTEM_STYLE[system][0])
    ax.plot([], [], linestyle="none", marker="*", markersize=9, color="#444444", label="first cnf")
    kinds = limit_line(ax, kinds)
    limit_legend(ax, kinds)
    ax.set_yscale("log")
    plain_numbers(ax.yaxis)
    ax.set_xlabel("iteration")
    ax.set_ylabel("e-nodes")
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)
    # legend above the axes
    ax.legend(frameon=False, ncol=3, fontsize=7, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    save(fig, f"cnf_trace_all_{name}")


def figure_scaling(plt, rows, family, xlabel, name, at_first_cnf=False):
    family_rows = rows_of(rows, family)
    if at_first_cnf:
        fields = (("enodes", "e-nodes at first cnf", "enodes"),
                  ("first_cnf_time", "time to first cnf [s]", "time"))
    else:
        fields = (("enodes", "e-nodes", "enodes"), ("t_total", "time [s]", "time"))
    for field, ylabel, suffix in fields:
        fig, ax = plt.subplots(figsize=(4.2, 2.6))
        kinds = scaling_plot(ax, family_rows, field, ylabel, at_first_cnf)
        kinds = limit_line(ax, kinds, field)
        limit_legend(ax, kinds, " before a cnf" if at_first_cnf else "")
        ax.set_xlabel(xlabel)
        ax.legend(frameon=False, fontsize=8)
        fig.tight_layout()
        save(fig, f"{name}_{suffix}")


def box_with_limits(plt, rows, value, ylabel, yscale, name, xticklabel, xlabel=None, field=None):
    """Box per system and size over saturated runs, limit runs as markers"""
    import random

    sizes = sorted({r["size"] for r in rows})
    # fixed jitter
    jitter = random.Random(0)
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    systems = [system for system in SYSTEM_ORDER if any(r["system"] == system for r in rows)]
    width = 0.8 / len(systems)
    kinds = set()
    for i, system in enumerate(systems):
        colour, marker = SYSTEM_STYLE[system]
        data, positions = [], []
        xs, ys, run_kinds = [], [], []
        for j, s in enumerate(sizes):
            pos = j + (i - len(systems) / 2 + 0.5) * width
            group = [r for r in rows if r["system"] == system and r["size"] == s and value(r) is not None]
            saturated = [value(r) for r in group if not limit_kind(r)]
            if saturated:
                data.append(saturated)
                positions.append(pos)
            for r in group:
                if limit_kind(r):
                    xs.append(pos + jitter.uniform(-0.3, 0.3) * width)
                    ys.append(value(r))
                    run_kinds.append(limit_kind(r))
        if data:
            # open markers are reserved for the node limit
            parts = ax.boxplot(data, positions=positions, widths=width * 0.8, patch_artist=True,
                               showfliers=True, flierprops={"marker": ".", "markersize": 5,
                                                            "markerfacecolor": colour,
                                                            "markeredgecolor": colour})
            for box in parts["boxes"]:
                box.set(facecolor=colour, edgecolor=colour, alpha=0.8)
            for key in ("whiskers", "caps", "medians"):
                for line in parts[key]:
                    line.set(color="#444444", linewidth=0.8)
        kinds |= plot_limits(ax, xs, ys, run_kinds, colour, marker, markersize=6.5)
        ax.plot([], [], color=colour, linewidth=6, label=display_name(system))
    kinds = limit_line(ax, kinds, field)
    limit_legend(ax, kinds)
    ax.set_xticks(range(len(sizes)), [xticklabel(s) for s in sizes])
    if xlabel:
        ax.set_xlabel(xlabel)
    ax.set_yscale(yscale)
    if field == "enodes":
        plain_numbers(ax.yaxis)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color="#e0e0e0", linewidth=0.5)
    # legend above the axes
    ax.legend(frameon=False, ncol=3, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    save(fig, name)


def figure_cost(plt, rows):
    """Extracted size relative to the smallest cnf found for the input"""
    random_rows = [r for r in rows_of(rows, "random") if r["system"] in SYSTEM_ORDER]
    best = {}
    for r in random_rows:
        if r.get("check") == "ok":
            best[r["input"]] = min(best.get(r["input"], r["cost"]), r["cost"])
    box_with_limits(plt, random_rows,
                    lambda r: r["cost"] / best[r["input"]] if r.get("check") == "ok" else None,
                    "size / smallest size", "linear", "cnf_random_cost_ratio", lambda s: f"{s} nodes")


def figure_random_enodes(plt, rows):
    """E-nodes at the stop on the random formulas"""
    random_rows = [r for r in rows_of(rows, "random") if r["system"] in SYSTEM_ORDER]
    box_with_limits(plt, random_rows, lambda r: r.get("enodes") or None, "e-nodes", "log",
                    "cnf_random_enodes", str, xlabel="formula size", field="enodes")


def tables(rows):
    columns = ["family", "input", "size", "system", "stop_reason", "check", "iterations", "enodes",
               "eclasses", "t_total", "t_total_min", "t_total_max", "t_search", "t_apply",
               "t_rebuild", "cost", "first_cnf_iteration", "first_cnf_time", "fn_calls", "reps"]
    order = {s: i for i, s in enumerate(SYSTEM_ORDER)}
    rows = sorted(rows, key=lambda r: (r.get("family", ""), r.get("size") or 0, r["input"],
                                       order.get(r["system"], 99)))
    write_csv(rows, OUT / "cnf_all.csv", columns)
    hand_order = {name: i for i, (name, _) in enumerate(HAND)}
    hand = sorted(rows_of(rows, "hand"), key=lambda r: (hand_order[r["input"]], order.get(r["system"], 99)))
    write_csv(hand, OUT / "cnf_hand.csv", columns)
    for family in ("dist", "neg_depth"):
        write_csv(rows_of(rows, family), OUT / f"cnf_{family}.csv", columns)

    # hand-written cases, * marks a limit
    wide = []
    for name, _ in HAND:
        row = {"input": name}
        for r in rows_of(rows, "hand"):
            if r["input"] == name:
                mark = "*" if r.get("stop_reason") in LIMIT_STOPS else ""
                row[r["system"]] = f"{r.get('enodes', '')}{mark}"
        wide.append(row)
    write_csv(wide, OUT / "cnf_hand_enodes_wide.csv", ["input"] + SYSTEM_ORDER)

    random_outcomes(rows_of(rows, "random"))


def outcome(r):
    """Returns saturated, limit or failed"""
    if r.get("check") != "ok":
        return "failed"
    return "limit" if r.get("stop_reason") in LIMIT_STOPS else "saturated"


def median(values):
    import statistics
    return statistics.median(values) if values else ""


def random_outcomes(random_rows):
    """Outcomes per system and size with median first cnf iteration and time"""
    sizes = sorted({r["size"] for r in random_rows})
    long, wide = [], []
    for system in [system for system in SYSTEM_ORDER if any(r["system"] == system for r in random_rows)]:
        wide_row = {"system": system}
        for s in sizes:
            group = [r for r in random_rows if r["system"] == system and r["size"] == s]
            counts = {k: sum(outcome(r) == k for r in group) for k in ("saturated", "limit", "failed")}
            first = [r for r in group if r.get("first_cnf_iteration") is not None]
            long.append({
                "system": system, "size": s, "inputs": len(group), **counts,
                "first_cnf_found": len(first),
                "first_cnf_iteration_median": median([r["first_cnf_iteration"] for r in first]),
                "first_cnf_time_median": median([r["first_cnf_time"] for r in first]),
            })
            wide_row[str(s)] = f"{counts['saturated']}/{counts['limit']}/{counts['failed']}"
        wide.append(wide_row)
    write_csv(long, OUT / "cnf_random_outcomes.csv",
              ["system", "size", "inputs", "saturated", "limit", "failed", "first_cnf_found",
               "first_cnf_iteration_median", "first_cnf_time_median"])
    # cells: saturated / limit / failed
    write_csv(wide, OUT / "cnf_random_outcomes_wide.csv", ["system"] + [str(s) for s in sizes])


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
    rows = summarise(records, keys=("input", "system"))
    figure_trace(plt, records)
    figure_trace_all(plt, records)
    # last iteration only confirms saturation
    figure_scaling(plt, rows, "dist", "number of conjunctions $n$ in dist($n$)", "cnf_scaling_dist",
                   at_first_cnf=True)
    figure_scaling(plt, rows, "neg_depth", "number of negations $d$ in neg($d$)", "cnf_scaling_neg_depth")
    figure_cost(plt, rows)
    figure_random_enodes(plt, rows)
    tables(rows)
