// runs one input with dull, egg rules or both, prints one json line per run
// called by scripts/eval_*.py
//
// eval --system <label> --start <term> [--dull <file>] [--rules <file>] [--goal <term>]
//      [--case <name>] [--input <name>] [--size <n>]
//      [--time 60] [--nodes 1000000] [--iterations 50] [--scheduler simple|backoff]
//      [--cost dull|ast-size|ast-depth|tiling|cnf] [--warmup 1] [--reps 5] [--trace]

use dull_lang::engine::{
    DullInterpreter, cost_function::DynCostFunction, dull_rewrite, read_counters, reset_counters,
    is_deadline_exceeded, set_execution_deadline,
};
use dull_lang::parser::{ast::Function, parse};
use egg::{
    AstDepth, AstSize, BackoffScheduler, CostFunction, Extractor, Id, Language, Pattern, RecExpr,
    Rewrite, Runner, SimpleScheduler, StopReason, SymbolLang,
};
use serde_json::{Value, json};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use std::time::{Duration, Instant};

/// Iterations and time until a cnf was first extractable
type FirstCnf = Arc<Mutex<Option<(usize, f64)>>>;

struct Options {
    system: String,
    case: String,
    input: String,
    size: Value,
    start: RecExpr<SymbolLang>,
    goal: Option<RecExpr<SymbolLang>>,
    dull: Option<String>,
    rules: Option<String>,
    time_limit: Duration,
    node_limit: usize,
    iteration_limit: usize,
    scheduler: String,
    cost: String,
    warmup: usize,
    reps: usize,
    trace: bool,
}

fn argument(arguments: &[String], name: &str) -> Option<String> {
    arguments
        .iter()
        .position(|argument| argument == name)
        .and_then(|position| arguments.get(position + 1).cloned())
}

fn parse_options() -> Options {
    let arguments: Vec<String> = std::env::args().collect();
    let get = |name: &str| argument(&arguments, name);
    let number = |name: &str, default: usize| get(name).map_or(default, |v| v.parse().unwrap());
    let size = get("--size").map_or(Value::Null, |v| {
        v.parse::<i64>().map(Value::from).unwrap_or(Value::from(v))
    });
    let dull = get("--dull");
    Options {
        system: get("--system").expect("missing --system"),
        case: get("--case").unwrap_or_default(),
        input: get("--input").unwrap_or_default(),
        size,
        start: get("--start")
            .expect("missing --start")
            .parse()
            .expect("start term"),
        goal: get("--goal").map(|g| g.parse().expect("goal term")),
        cost: get("--cost")
            .unwrap_or_else(|| if dull.is_some() { "dull" } else { "ast-size" }.into()),
        dull,
        rules: get("--rules"),
        time_limit: Duration::from_secs_f64(get("--time").map_or(60.0, |v| v.parse().unwrap())),
        node_limit: number("--nodes", 1_000_000),
        iteration_limit: number("--iterations", 50),
        scheduler: get("--scheduler").unwrap_or_else(|| "simple".into()),
        warmup: number("--warmup", 1),
        reps: number("--reps", 5),
        trace: arguments.iter().any(|a| a == "--trace"),
    }
}

fn load_rules(path: &str) -> Vec<Rewrite<SymbolLang, ()>> {
    let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("rule file {path}: {e}"));
    let mut rules = Vec::new();
    for line in text.lines() {
        let line = line.split('#').next().unwrap().trim();
        if line.is_empty() {
            continue;
        }
        let (name, body) = line
            .split_once(':')
            .unwrap_or_else(|| panic!("bad rule: {line}"));
        let name = name.trim();
        let (lhs, rhs, both) = if let Some((l, r)) = body.split_once("<=>") {
            (l, r, true)
        } else {
            let (l, r) = body
                .split_once("=>")
                .unwrap_or_else(|| panic!("bad rule: {line}"));
            (l, r, false)
        };
        let lhs: Pattern<SymbolLang> = lhs.trim().parse().expect("lhs pattern");
        let rhs: Pattern<SymbolLang> = rhs.trim().parse().expect("rhs pattern");
        rules.push(Rewrite::new(name.to_string(), lhs.clone(), rhs.clone()).unwrap());
        if both {
            rules.push(Rewrite::new(format!("{name}-rev"), rhs, lhs).unwrap());
        }
    }
    rules
}

/// Penalises Tile nodes so that the tiled program is extracted
struct TilingCost;

impl CostFunction<SymbolLang> for TilingCost {
    type Cost = usize;
    fn cost<C: FnMut(Id) -> usize>(&mut self, enode: &SymbolLang, mut costs: C) -> usize {
        let base = if enode.op.as_str().starts_with("Tile") {
            1000
        } else {
            1
        };
        enode.fold(base, |acc, id| acc.saturating_add(costs(id)))
    }
}

/// Lexicographic (cnf violations, size)
/// Kind: 0 atom, 1 negated atom, 2 clause, 3 conjunction
struct CnfCost;

impl CostFunction<SymbolLang> for CnfCost {
    type Cost = (usize, usize, u8);
    fn cost<C: FnMut(Id) -> Self::Cost>(&mut self, enode: &SymbolLang, mut costs: C) -> Self::Cost {
        let children: Vec<Self::Cost> = enode.children().iter().map(|&id| costs(id)).collect();
        let violations: usize = children.iter().map(|c| c.0).sum();
        let size: usize = 1 + children.iter().map(|c| c.1).sum::<usize>();
        let (extra, kind) = match enode.op.as_str() {
            "Not" => (usize::from(children[0].2 != 0), 1),
            "Or" => (children.iter().filter(|c| c.2 == 3).count(), 2),
            "And" => (0, 3),
            // other operators with children are never cnf
            _ if !children.is_empty() => (1, 0),
            _ => (0, 0),
        };
        (violations + extra, size, kind)
    }
}

fn extract(
    options: &Options,
    interpreter: Option<&DullInterpreter>,
    runner: &Runner<SymbolLang, ()>,
    root: Id,
) -> (Value, String, Option<usize>) {
    let egraph = &runner.egraph;
    let mut violations = None;
    let (cost, best) = match options.cost.as_str() {
        "ast-size" => {
            let (c, b) = Extractor::new(egraph, AstSize).find_best(root);
            (json!(c), b)
        }
        "ast-depth" => {
            let (c, b) = Extractor::new(egraph, AstDepth).find_best(root);
            (json!(c), b)
        }
        "tiling" => {
            let (c, b) = Extractor::new(egraph, TilingCost).find_best(root);
            (json!(c), b)
        }
        "cnf" => {
            let ((v, size, _), b) = Extractor::new(egraph, CnfCost).find_best(root);
            violations = Some(v);
            (json!(size), b)
        }
        "dull" => {
            let cost_function =
                interpreter.map_or(DynCostFunction::AstSize, |i| i.get_cost_function(egraph));
            let (c, b) = Extractor::new(egraph, cost_function).find_best(root);
            (json!(c), b)
        }
        other => panic!("unknown cost function {other}"),
    };
    (cost, best.to_string(), violations)
}

fn stop_reason_name(reason: &Option<StopReason>) -> String {
    match reason {
        Some(StopReason::Other(reason)) => reason.clone(),
        Some(StopReason::Saturated) => "Saturated".into(),
        Some(StopReason::IterationLimit(_)) => "IterationLimit".into(),
        Some(StopReason::NodeLimit(_)) => "NodeLimit".into(),
        Some(StopReason::TimeLimit(_)) => "TimeLimit".into(),
        None => "None".into(),
    }
}

fn goal_in_root(runner: &Runner<SymbolLang, ()>, goal: &RecExpr<SymbolLang>, root: Id) -> bool {
    runner
        .egraph
        .lookup_expr(goal)
        .is_some_and(|id| runner.egraph.find(id) == runner.egraph.find(root))
}

/// Grace period before the watchdog ends a run that is stuck after the deadline
/// Freeing a blown-up search can take minutes when the machine swaps
const WATCHDOG_GRACE: Duration = Duration::from_secs(5);

fn spawn_watchdog(
    options: &Options,
    rep: usize,
    start_time: Instant,
    sizes: Arc<Mutex<Vec<(usize, usize)>>>,
    first_cnf: FirstCnf,
    finished: Arc<AtomicBool>,
) {
    let give_up = start_time + options.time_limit + WATCHDOG_GRACE;
    let base = json!({
        "case": options.case,
        "input": options.input,
        "size": options.size,
        "system": options.system,
        "rep": rep,
        "goal_found": options.goal.as_ref().map(|_| false),
        "dull": options.dull,
        "rules": options.rules,
        "limits": {
            "time": options.time_limit.as_secs_f64(),
            "nodes": options.node_limit,
            "iterations": options.iteration_limit,
            "scheduler": options.scheduler,
        },
    });
    std::thread::spawn(move || {
        while Instant::now() < give_up {
            if finished.load(Ordering::Acquire) {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        if finished.load(Ordering::Acquire) {
            return;
        }
        let sizes = sizes.lock().unwrap().clone();
        let (enodes, eclasses) = sizes.last().copied().unwrap_or((0, 0));
        let counters = read_counters();
        let mut record = base;
        record["stop_reason"] = "TimeLimit".into();
        record["interrupted"] = true.into();
        record["iterations"] = sizes.len().saturating_sub(1).into();
        record["enodes"] = enodes.into();
        record["eclasses"] = eclasses.into();
        record["t_wall"] = start_time.elapsed().as_secs_f64().into();
        record["main_evals"] = counters.main_evals.into();
        record["fn_calls"] = counters.fn_calls.into();
        record["memo_hits"] = counters.memo_hits.into();
        record["results"] = counters.results.into();
        record["trace_enodes"] = sizes.iter().map(|s| s.0).collect::<Vec<_>>().into();
        record["trace_eclasses"] = sizes.iter().map(|s| s.1).collect::<Vec<_>>().into();
        let first = *first_cnf.lock().unwrap();
        record["first_cnf_iteration"] = first.map(|f| f.0).into();
        record["first_cnf_time"] = first.map(|f| f.1).into();
        println!("{record}");
        use std::io::Write;
        std::io::stdout().flush().ok();
        std::process::exit(0);
    });
}

fn run_once(options: &Options, functions: Option<&Vec<Function>>, rep: usize) -> Value {
    let mut rules = options.rules.as_deref().map(load_rules).unwrap_or_default();
    if let Some(functions) = functions {
        rules.push(dull_rewrite("dull-main", functions.clone()));
    }
    let interpreter = functions.map(|f| DullInterpreter::new(f.clone()));

    let runner: Runner<SymbolLang, ()> = Runner::default().with_expr(&options.start);
    let root = *runner.roots.last().unwrap();
    let runner = runner
        .with_iter_limit(options.iteration_limit)
        .with_node_limit(options.node_limit)
        .with_time_limit(options.time_limit);
    let runner = match options.scheduler.as_str() {
        "simple" => runner.with_scheduler(SimpleScheduler),
        "backoff" => runner.with_scheduler(BackoffScheduler::default()),
        other => panic!("unknown scheduler {other}"),
    };
    // Iteration::egraph_nodes is the hashcons size, so count in a hook
    let sizes: Arc<Mutex<Vec<(usize, usize)>>> = Arc::default();
    let sizes_for_hook = sizes.clone();
    let runner = runner.with_hook(move |runner| {
        let egraph = &runner.egraph;
        sizes_for_hook
            .lock()
            .unwrap()
            .push((egraph.total_number_of_nodes(), egraph.number_of_classes()));
        Ok(())
    });
    // first iteration with a cnf, not counted in t_total
    let first_cnf: FirstCnf = Arc::default();
    let first_cnf_for_hook = first_cnf.clone();
    let runner = if options.cost == "cnf" {
        runner.with_hook(move |runner| {
            let mut first = first_cnf_for_hook.lock().unwrap();
            if first.is_none() {
                let ((violations, _, _), _) =
                    Extractor::new(&runner.egraph, CnfCost).find_best(root);
                if violations == 0 {
                    let time = runner.iterations.iter().map(|i| i.total_time).sum::<f64>() + 0.0;
                    *first = Some((runner.iterations.len(), time));
                }
            }
            Ok(())
        })
    } else {
        runner
    };
    let runner = match options.goal.clone() {
        Some(goal) => runner.with_hook(move |runner| {
            if goal_in_root(runner, &goal, root) {
                Err("Done".into())
            } else {
                Ok(())
            }
        }),
        None => runner,
    };

    reset_counters();
    let start_time = Instant::now();
    // egg checks the time limit only between iterations
    set_execution_deadline(Some(start_time + options.time_limit));
    let finished = Arc::new(AtomicBool::new(false));
    spawn_watchdog(options, rep, start_time, sizes.clone(), first_cnf.clone(), finished.clone());
    let runner = runner.run(&rules);
    finished.store(true, Ordering::Release);
    // a cut-off dull search looks saturated to egg
    let deadline_hit = is_deadline_exceeded();
    set_execution_deadline(None);
    let wall_time = start_time.elapsed().as_secs_f64();
    let counters = read_counters();

    let sum = |f: fn(&egg::Iteration<()>) -> f64| runner.iterations.iter().map(f).sum::<f64>();
    let goal_found = options
        .goal
        .as_ref()
        .map(|goal| goal_in_root(&runner, goal, root));
    let (cost, extracted, cnf_violations) = extract(options, interpreter.as_ref(), &runner, root);
    // hook misses a cnf in the final e-graph
    let first_cnf = first_cnf.lock().unwrap().or_else(|| {
        (cnf_violations == Some(0)).then(|| (runner.iterations.len(), sum(|i| i.total_time)))
    });

    let mut record = json!({
        "case": options.case,
        "input": options.input,
        "size": options.size,
        "system": options.system,
        "rep": rep,
        "goal_found": goal_found,
        "stop_reason": match &runner.stop_reason {
            Some(StopReason::Saturated) if deadline_hit => "TimeLimit".to_string(),
            reason => stop_reason_name(reason),
        },
        "deadline_hit": deadline_hit,
        "first_cnf_iteration": first_cnf.map(|f| f.0),
        "first_cnf_time": first_cnf.map(|f| f.1),
        "iterations": runner.iterations.len(),
        "enodes": runner.egraph.total_number_of_nodes(),
        "eclasses": runner.egraph.number_of_classes(),
        "t_total": sum(|i| i.total_time),
        "t_wall": wall_time,
        "t_search": sum(|i| i.search_time),
        "t_apply": sum(|i| i.apply_time),
        "t_rebuild": sum(|i| i.rebuild_time),
        "cost": cost,
        "extracted": extracted,
        "cnf_violations": cnf_violations,
        "main_evals": counters.main_evals,
        "fn_calls": counters.fn_calls,
        "memo_hits": counters.memo_hits,
        "results": counters.results,
        "dull": options.dull,
        "rules": options.rules,
        "limits": {
            "time": options.time_limit.as_secs_f64(),
            "nodes": options.node_limit,
            "iterations": options.iteration_limit,
            "scheduler": options.scheduler,
        },
    });
    if options.trace {
        let mut sizes = sizes.lock().unwrap().clone();
        sizes.push((runner.egraph.total_number_of_nodes(), runner.egraph.number_of_classes()));
        // sizes at the start of each iteration, last one is final
        record["trace_enodes"] = sizes.iter().map(|s| s.0).collect::<Vec<_>>().into();
        record["trace_eclasses"] = sizes.iter().map(|s| s.1).collect::<Vec<_>>().into();
        let trace: Vec<Value> = runner
            .iterations
            .iter()
            .map(|i| {
                json!({
                    "memo": i.egraph_nodes,
                    "t_search": i.search_time,
                    "t_apply": i.apply_time,
                    "t_rebuild": i.rebuild_time,
                    "applied": i.applied.values().sum::<usize>(),
                })
            })
            .collect();
        record["trace"] = Value::from(trace);
    }
    record
}

fn main() {
    env_logger::init();
    let options = parse_options();
    let functions = options.dull.as_ref().map(|path| {
        let source = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path}: {e}"));
        parse("eval", &source)
    });
    assert!(
        functions.is_some() || options.rules.is_some(),
        "need --dull, --rules or both"
    );
    for _ in 0..options.warmup {
        run_once(&options, functions.as_ref(), 0);
    }
    for rep in 1..=options.reps {
        println!("{}", run_once(&options, functions.as_ref(), rep));
    }
}
