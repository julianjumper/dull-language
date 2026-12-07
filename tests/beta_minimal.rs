// small beta reduction terms for every dull variant
// egg-rise settings, but node limit 100k and time limit 30 s
// run with --nocapture for the result table

use dull_lang::engine::{compile_dull_program, set_execution_deadline};
use egg::{Id, RecExpr, Runner, SimpleScheduler, StopReason, SymbolLang};
use std::sync::Mutex;
use std::time::{Duration, Instant};

const TIME_LIMIT: Duration = Duration::from_secs(30);

/// Dull deadline is global, so tests run one at a time
static SERIAL_LOCK: Mutex<()> = Mutex::new(());

const EXPLICIT: &str = include_str!("../benches/cases/dull_programs/beta/explicit.dull");
const EXTRACTION: &str = include_str!("../benches/cases/dull_programs/beta/extraction.dull");

const OMEGA: &str = "(App (Lam (App (Var Z) (Var Z))) (Lam (App (Var Z) (Var Z))))";
const W3W3: &str =
    "(App (Lam (App (App (Var Z) (Var Z)) (Var Z))) (Lam (App (App (Var Z) (Var Z)) (Var Z))))";

struct Case {
    name: &'static str,
    start: String,
    goal: Option<&'static str>,
    forbidden: &'static [&'static str],
}

fn case(
    name: &'static str,
    start: &str,
    goal: Option<&'static str>,
    forbidden: &'static [&'static str],
) -> Case {
    Case {
        name,
        start: start.to_string(),
        goal,
        forbidden,
    }
}

/// Map fusion and fission with bound functions, needs shifting
fn map_cases() -> Vec<Case> {
    vec![
        // fusion shifts both functions under the new lambda
        case(
            "M1_fusion_shifts_functions",
            "(Lam (Lam (Lam (App (App Map (Var (S (S Z)))) (App (App Map (Var (S Z))) (Var Z))))))",
            Some("(Lam (Lam (Lam (App (App Map (Lam (App (Var (S (S (S Z)))) (App (Var (S (S Z))) (Var Z))))) (Var Z)))))"),
            &["(Lam (Lam (Lam (App (App Map (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z))))) (Var Z)))))"],
        ),
        // fission shifts the inner body with cutoff 1, goal needs eta
        case(
            "M2_fission_shifts_inner_body",
            "(Lam (Lam (App Map (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z)))))))",
            Some("(Lam (Lam (Lam (App (App Map (Var (S (S Z)))) (App (App Map (Var (S Z))) (Var Z))))))"),
            &[],
        ),
        // function is bound variable %0, no fission
        case(
            "M3_fission_side_condition",
            "(App Map (Lam (App (Var Z) (App g (Var Z)))))",
            None,
            &["(Lam (App (App Map (Var Z)) (App (App Map (Lam (App g (Var Z)))) (Var Z))))"],
        ),
    ]
}

/// Hand-written terms and small egg-rise cases
fn core_cases() -> Vec<Case> {
    vec![
        // hand-written
        case("C1_basic_beta", "(App (Lam (Var Z)) a)", Some("a"), &[]),
        case("C2_duplication", "(App (Lam (App (Var Z) (Var Z))) a)", Some("(App a a)"), &[]),
        case("C3_shadowing", "(App (Lam (Lam (Var Z))) a)", Some("(Lam (Var Z))"), &[]),
        case(
            "C4_two_steps_decrement",
            "(App (App (Lam (Lam (Var (S Z)))) a) b)",
            Some("a"),
            &["b"],
        ),
        case(
            "C5_shift_under_binder",
            "(Lam (App (Lam (Lam (Var (S Z)))) (Var Z)))",
            Some("(Lam (Lam (Var (S Z))))"),
            &["(Lam (Lam (Var Z)))"],
        ),
        case(
            "C6_eta_shift_down",
            "(Lam (Lam (App (Var (S Z)) (Var Z))))",
            Some("(Lam (Var Z))"),
            &["(Lam (Var (S Z)))"],
        ),
        case("C7_eta_side_condition", "(Lam (App (Var Z) (Var Z)))", None, &["(Var Z)"]),
        case("C8_omega", OMEGA, None, &["(App (Var Z) (Var Z))", "(Var Z)"]),
        case("C8b_w3w3_growing", W3W3, None, &["(App (Var Z) (Var Z))", "(Var Z)"]),
        Case {
            name: "C9_divergent_arg_discarded",
            start: format!("(App (Lam (Lam (Var Z))) {OMEGA})"),
            goal: Some("(Lam (Var Z))"),
            forbidden: &[],
        },
        case(
            "C10_lambda_under_binder",
            "(App (Lam (Lam (Var (S Z)))) (Lam (Var Z)))",
            Some("(Lam (Lam (Var Z)))"),
            &[],
        ),
        // egg-rise cases
        case("beta_reduction_identity", "(App (Lam (Var Z)) a)", Some("a"), &[]),
        case(
            "beta_reduction_duplicate_arg",
            "(App (Lam (App (Var Z) (Var Z))) a)",
            Some("(App a a)"),
            &[],
        ),
        case(
            "beta_reduction_church_two_identity",
            "(App (App (Lam (Lam (App (Var (S Z)) (App (Var (S Z)) (Var Z))))) (Lam (Var Z))) z)",
            Some("z"),
            &[],
        ),
        case(
            "beta_reduction_skk_combinator",
            "(App (App (App (Lam (Lam (Lam (App (App (Var (S (S Z))) (Var Z)) (App (Var (S Z)) (Var Z)))))) (Lam (Lam (Var (S Z))))) (Lam (Lam (Var (S Z))))) z)",
            Some("z"),
            &[],
        ),
        case("simple-eta-reduction", "(App (Lam (App map (Var Z))) f)", Some("(App map f)"), &[]),
        case(
            "lambda-under",
            "(Lam (App (App add 4) (App (Lam (Var Z)) 4)))",
            Some("(Lam (App (App add 4) 4))"),
            &[],
        ),
    ]
}

struct Outcome {
    found: Option<bool>,
    forbidden_hit: Vec<&'static str>,
    stop: String,
    iterations: usize,
    nodes: usize,
    classes: usize,
    milliseconds: u128,
}

fn in_class(runner: &Runner<SymbolLang, ()>, root: Id, term: &str) -> bool {
    let expr: RecExpr<SymbolLang> = term.parse().unwrap();
    runner
        .egraph
        .lookup_expr(&expr)
        .is_some_and(|id| runner.egraph.find(id) == runner.egraph.find(root))
}

fn run_case(source: &str, test_case: &Case) -> Outcome {
    let rewrite = compile_dull_program("dull-beta", source);
    let start: RecExpr<SymbolLang> = test_case.start.parse().unwrap();
    let mut runner: Runner<SymbolLang, ()> = Runner::default().with_expr(&start);
    let root = *runner.roots.last().unwrap();

    let goal: Option<RecExpr<SymbolLang>> = test_case.goal.map(|goal| goal.parse().unwrap());
    let start_time = Instant::now();
    // egg checks the time limit only between iterations
    set_execution_deadline(Some(start_time + TIME_LIMIT));
    runner = runner
        .with_scheduler(SimpleScheduler)
        .with_iter_limit(50)
        .with_node_limit(100_000)
        .with_time_limit(TIME_LIMIT)
        .with_hook(move |runner| match &goal {
            Some(goal)
                if runner
                    .egraph
                    .lookup_expr(goal)
                    .is_some_and(|id| runner.egraph.find(id) == runner.egraph.find(root)) =>
            {
                Err("Done".into())
            }
            _ => Ok(()),
        })
        .run(&[rewrite]);
    set_execution_deadline(None);
    let milliseconds = start_time.elapsed().as_millis();

    let stop = match &runner.stop_reason {
        Some(StopReason::Other(reason)) => reason.clone(),
        Some(StopReason::Saturated) => "Saturated".into(),
        Some(StopReason::IterationLimit(_)) => "IterLimit".into(),
        Some(StopReason::NodeLimit(_)) => "NodeLimit".into(),
        Some(StopReason::TimeLimit(_)) => "TimeLimit".into(),
        None => "?".into(),
    };
    Outcome {
        found: test_case.goal.map(|goal| in_class(&runner, root, goal)),
        forbidden_hit: test_case
            .forbidden
            .iter()
            .copied()
            .filter(|forbidden_term| in_class(&runner, root, forbidden_term))
            .collect(),
        stop,
        iterations: runner.iterations.len(),
        nodes: runner.egraph.total_number_of_nodes(),
        classes: runner.egraph.number_of_classes(),
        milliseconds,
    }
}

fn run_variant(variant: &str, source: &str, cases: &[Case]) {
    let _guard = SERIAL_LOCK
        .lock()
        .unwrap_or_else(|error| error.into_inner());
    println!("\n== {variant} ==");
    println!(
        "{:<36} {:>6} {:>10} {:>10} {:>8} {:>8} {:>12}",
        "case", "found", "stop", "iterations", "nodes", "classes", "milliseconds"
    );
    let mut failures = vec![];
    for test_case in cases {
        let outcome = run_case(source, test_case);
        let found = match outcome.found {
            Some(true) => "yes",
            Some(false) => "NO",
            None => "-",
        };
        println!(
            "{:<36} {:>6} {:>10} {:>10} {:>8} {:>8} {:>12}",
            test_case.name,
            found,
            outcome.stop,
            outcome.iterations,
            outcome.nodes,
            outcome.classes,
            outcome.milliseconds
        );
        if outcome.found == Some(false) {
            failures.push(format!(
                "{}: goal {} not reached",
                test_case.name,
                test_case.goal.unwrap()
            ));
        }
        for forbidden_term in &outcome.forbidden_hit {
            failures.push(format!(
                "{}: UNSOUND, forbidden term {forbidden_term} is in the root class",
                test_case.name
            ));
        }
    }
    assert!(
        failures.is_empty(),
        "{variant} failures:\n  {}",
        failures.join("\n  ")
    );
}

#[test]
fn explicit() {
    let mut cases = map_cases();
    cases.extend(core_cases());
    run_variant("explicit", EXPLICIT, &cases);
}

#[test]
fn extraction() {
    let mut cases = map_cases();
    cases.extend(core_cases());
    run_variant("extraction", EXTRACTION, &cases);
}
