// one beta reduction run with the egg-rise settings, prints one json line
// beta_bench --dull <file> --start <term> --goal <term> [--time 240] [--iterations 50] [--nodes 10000000]

use dull_lang::engine::{compile_dull_program, set_execution_deadline};
use egg::{RecExpr, Runner, SimpleScheduler, StopReason, SymbolLang};
use std::time::{Duration, Instant};

fn argument(arguments: &[String], name: &str) -> Option<String> {
    arguments
        .iter()
        .position(|argument| argument == name)
        .and_then(|position| arguments.get(position + 1).cloned())
}

fn main() {
    let arguments: Vec<String> = std::env::args().collect();
    let required = |name: &str| {
        argument(&arguments, name).unwrap_or_else(|| panic!("missing argument {name}"))
    };
    let program_path = required("--dull");
    let start: RecExpr<SymbolLang> = required("--start").parse().expect("start term");
    let goal: RecExpr<SymbolLang> = required("--goal").parse().expect("goal term");
    let time_limit = Duration::from_secs(
        argument(&arguments, "--time").map_or(240, |value| value.parse().unwrap()),
    );
    let iteration_limit =
        argument(&arguments, "--iterations").map_or(50, |value| value.parse().unwrap());
    let node_limit =
        argument(&arguments, "--nodes").map_or(10_000_000, |value| value.parse().unwrap());

    let source = std::fs::read_to_string(&program_path).expect("dull program");
    let rewrite = compile_dull_program("beta-bench", &source);
    let mut runner: Runner<SymbolLang, ()> = Runner::default().with_expr(&start);
    let root = *runner.roots.last().unwrap();
    let goal_for_hook = goal.clone();

    let start_time = Instant::now();
    // egg checks the time limit only between iterations
    set_execution_deadline(Some(start_time + time_limit));
    let runner = runner
        .with_scheduler(SimpleScheduler)
        .with_iter_limit(iteration_limit)
        .with_node_limit(node_limit)
        .with_time_limit(time_limit)
        .with_hook(move |runner| {
            let found = runner
                .egraph
                .lookup_expr(&goal_for_hook)
                .is_some_and(|id| runner.egraph.find(id) == runner.egraph.find(root));
            if found { Err("Done".into()) } else { Ok(()) }
        })
        .run(&[rewrite]);
    set_execution_deadline(None);
    let wall_time = start_time.elapsed().as_secs_f64();
    // sum of iteration times, same as egg-rise reports
    let total_time: f64 = runner
        .iterations
        .iter()
        .map(|iteration| iteration.total_time)
        .sum();

    let found = runner
        .egraph
        .lookup_expr(&goal)
        .is_some_and(|id| runner.egraph.find(id) == runner.egraph.find(root));
    let stop_reason = match &runner.stop_reason {
        Some(StopReason::Other(reason)) => reason.clone(),
        Some(StopReason::Saturated) => "Saturated".into(),
        Some(StopReason::IterationLimit(_)) => "IterationLimit".into(),
        Some(StopReason::NodeLimit(_)) => "NodeLimit".into(),
        Some(StopReason::TimeLimit(_)) => "TimeLimit".into(),
        None => "None".into(),
    };
    println!(
        "{{\"found\": {found}, \"stop_reason\": \"{stop_reason}\", \"iterations\": {}, \"nodes\": {}, \"classes\": {}, \"time_seconds\": {:.6}, \"wall_time_seconds\": {:.6}}}",
        runner.iterations.len(),
        runner.egraph.total_number_of_nodes(),
        runner.egraph.number_of_classes(),
        total_time,
        wall_time
    );
}
