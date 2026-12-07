# Dull – Unifying functional programming and strategic rewriting with equality saturation

Dull is a small functional language whose programs run as rewrites inside an egg e-graph.
This repository contains the interpreter and the evaluation of the thesis.

## Project structure

```
src/                     the Dull language
├── parser/              parser and ast
├── engine/              interpreter: searcher, applier, pattern matching, cost function
├── bin/eval.rs          binary that runs one input with Dull and/or egg rules, used by the evaluation
└── main.rs              runs a single Dull program on one input

scripts/                 evaluation scripts (eval_cnf.py, eval_beta.py, eval_tiling.py and helpers)
benches/cases/
├── dull_programs/       Dull programs, the ones of the evaluation are cnf*.dull, tiling.dull and beta/
└── rules/               egg rule files of the baselines
benches/elevate/
├── shine/               Elevate (git submodule)
└── tilingEvaluation.scala   Elevate side of the loop tiling case study
benches/egg-rise/
└── egg-rise.patch       compile fix and added inputs for egg-rise

results/                 output of the evaluation scripts (not tracked)
thesis_results/          conserved copy of the figures and tables used in the thesis
tests/
```

Directories named `random/` hold legacy files from experiments that are not part of the evaluation.

## Results of the thesis

`thesis_results/` includes the figures and CSV files that the thesis uses. It is a copy for the thesis so running the evaluation again does not change it.

| Thesis | File in `thesis_results/` |
|---|---|
| CNF: e-nodes per iteration on dist(3) | `cnf/cnf_trace_dist_3` |
| CNF: hand-written formulas (table) | `cnf/cnf_hand.csv` |
| CNF: e-nodes on neg(d) | `cnf/cnf_scaling_neg_depth_enodes` |
| CNF: e-nodes at the first CNF on dist(n) | `cnf/cnf_scaling_dist_enodes` |
| CNF: dist(8) to dist(12) (table) | `cnf/cnf_dist.csv` |
| CNF: random formulas (table) | `cnf/cnf_all.csv`, rows with family `random` |
| CNF: e-nodes per iteration on the random formula with 85 nodes | `cnf/cnf_trace_all_random_80_1` |
| Beta: first group of inputs (table) | `beta/beta_cases_wide.csv` |
| Beta: e-nodes and function calls on compose(n) | `beta/beta_compose_enodes`, `beta/beta_compose_calls`, data in `beta/beta_compose.csv` |
| Beta: example for extraction based substitution (table) | `beta/beta_witness_wide.csv`, row `w3` |
| Beta: lines of code | `beta/beta_loc.csv` |
| Tiling: test cases of Elevate (table) | `tiling/tiling_cases.csv` |
| Tiling: e-nodes on the cases d on d | `tiling/tiling_enodes_dimension` |
| Tiling: robustness variants (table) | `tiling/tiling_robust.csv` |
| Tiling: lines of code | `tiling/tiling_loc.csv` |
| Tiling: published results of Koehler et al. | `tiling/koehler/results.csv`, source in `tiling/koehler/SOURCE.md` |

## Running the evaluation

### Requirements

- Rust (tested with 1.95)
- Python 3 with matplotlib and numpy in `.venv`:
  ```bash
  python3 -m venv .venv
  ```
  ```bash
  .venv/bin/pip install matplotlib numpy
  ```
- beta reduction: a clean clone of [egg-rise](https://github.com/Bastacyclop/egg-rise) at commit `ff30122` next to this repository at `../egg-rise` (or change the path in the scripts).
- loop tiling: sbt and Java 17 for Elevate. The scripts use `$JAVA_HOME_17` as the Java home.

Clone with the submodule so that Elevate is available:

```bash
git clone --recursive <repository url>
```

### Commands

| Command | Runs |
|---|---|
| `make cnf_evaluation` | CNF case study: measurement, figures and tables |
| `make beta_evaluation` | beta reduction case study: measurement, figures, tables |
| `make loop_evaluation` | loop tiling case study: Dull and egg, then Elevate via sbt, then figures and tables |
| `make evaluation` | all three |

The scripts build `target/release/eval` themselves. The case studies can takes very long,
because of the many runs that end at the time limit.

The scripts can also be called step by step, for example:

```bash
.venv/bin/python scripts/eval_cnf.py run
```
```bash
.venv/bin/python scripts/eval_cnf.py plot
```

`eval_cnf.py` and `eval_beta.py` take `--quick` as an option for a small subset with shorter limits.

## Running Dull

```bash
cargo run --bin dull-lang -- --input "(Not (Not (Or a b)))" benches/cases/dull_programs/cnf.dull
```

```bash
cargo test
```
