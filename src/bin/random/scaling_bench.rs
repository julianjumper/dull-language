use std::env;
use std::str::FromStr;
use std::time::Instant;
use dull_lang::engine::compile_dull_program;
use egg::{Extractor, RecExpr, Runner, SymbolLang};

fn make_debruijn_compose(n: usize) -> (String, String) {
    let mut inner = "(Var Z)".to_string();
    for _ in 1..n {
        inner = format!("(App (App (Var (S Z)) (Var Z)) {})", inner);
    }
    let start = format!(
        "(App (Lam (App (Lam {}) (Lam (App inc (Var Z))))) (Lam (Lam (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z)))))))",
        inner
    );
    let mut goal_inner = "(Var Z)".to_string();
    for _ in 0..n {
        goal_inner = format!("(App inc {})", goal_inner);
    }
    let goal = format!("(Lam {})", goal_inner);
    (start, goal)
}

fn make_named_compose(n: usize) -> (String, String) {
    if n == 1 {
        let start = "(App (Lam compose (App (Lam add1 (Var add1)) (Lam y (App (Var inc) (Var y))))) (Lam f (Lam g (Lam x (App (Var f) (App (Var g) (Var x)))))))".to_string();
        let goal = "(Lam y (App (Var inc) (Var y)))".to_string();
        return (start, goal);
    }
    let mut inner = "(Var add1)".to_string();
    for _ in 1..n {
        inner = format!("(App (App (Var compose) (Var add1)) {})", inner);
    }
    let start = format!(
        "(App (Lam compose (App (Lam add1 {}) (Lam y (App (Var inc) (Var y))))) (Lam f (Lam g (Lam x (App (Var f) (App (Var g) (Var x)))))))",
        inner
    );
    let mut goal_inner = "(Var x)".to_string();
    for _ in 0..n {
        goal_inner = format!("(App (Var inc) {})", goal_inner);
    }
    let goal = format!("(Lam x {})", goal_inner);
    (start, goal)
}

fn make_fission(n: usize) -> (String, String) {
    let k = n / 2;
    let mut inner = "(Var Z)".to_string();
    for i in 1..=n {
        inner = format!("(App f{} {})", i, inner);
    }
    let start = format!("(Map (Lam {}) in)", inner);

    let mut inner1 = "(Var Z)".to_string();
    for i in 1..=k {
        inner1 = format!("(App f{} {})", i, inner1);
    }
    let mut inner2 = "(Var Z)".to_string();
    for i in (k + 1)..=n {
        inner2 = format!("(App f{} {})", i, inner2);
    }
    let goal = format!("(Lam (Map (Lam {}) (Map (Lam {}) (Var Z))))", inner2, inner1);
    (start, goal)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: scaling_bench [<benchmark>] <n> <variant>");
        eprintln!("Benchmarks: reduction (default), fission");
        eprintln!("Variants: extraction_debruijn, explicit_debruijn, explicit_name, extraction_name");
        std::process::exit(1);
    }

    let (bench_type, n, variant): (String, usize, String) = if args.len() == 3 {
        ("reduction".to_string(), args[1].parse().expect("Invalid n"), args[2].clone())
    } else {
        (args[1].clone(), args[2].parse().expect("Invalid n"), args[3].clone())
    };

    let (dull_source, is_named) = match variant.as_str() {
        "extraction_debruijn" => (include_str!("../../../benches/cases/dull_programs/koehler_extraction_debruijn.dull"), false),
        "explicit_debruijn" => (include_str!("../../../benches/cases/dull_programs/koehler_explicit_debruijn.dull"), false),
        _ => panic!("Unknown variant: {}", variant),
    };

    let (start_str, goal_str) = match bench_type.as_str() {
        "fission" => make_fission(n),
        _ => if is_named {
            make_named_compose(n)
        } else {
            make_debruijn_compose(n)
        },
    };

    let name_static: &'static str = Box::leak(format!("dull-scale-{}", variant).into_boxed_str());
    let rw = compile_dull_program(name_static, dull_source);
    let mut runner: Runner<SymbolLang, ()> = Runner::new(());

    let start_expr = RecExpr::from_str(&start_str).expect("Failed to parse start expr");
    let goal_expr = RecExpr::from_str(&goal_str).expect("Failed to parse goal expr");
    let start_id = runner.egraph.add_expr(&start_expr);

    let start_time = Instant::now();
    let time_limit = std::time::Duration::from_secs(10);
    dull_lang::engine::set_execution_deadline(Some(start_time + time_limit));
    let goal_check = goal_expr.clone();
    let runner = runner
        .with_iter_limit(30)
        .with_time_limit(time_limit)
        .with_node_limit(1_000_000)
        .with_hook(move |runner| {
            let iter = runner.iterations.len();
            let gid_opt = runner.egraph.lookup_expr(&goal_check);
            let root = runner.egraph.find(start_id);
            eprintln!("Hook iter {}: goal_lookup = {:?}, root = {:?}", iter, gid_opt, root);
            if let Some(gid) = gid_opt {
                if runner.egraph.find(gid) == root {
                    return Err("Done".to_string());
                }
            }
            Ok(())
        })
        .run(&[rw]);
    dull_lang::engine::set_execution_deadline(None);
    let elapsed = start_time.elapsed();

    let root_id = runner.egraph.find(start_id);
    let (_best_cost, best_expr) = Extractor::new(&runner.egraph, egg::AstSize).find_best(root_id);

    let goal_in_class = runner.egraph.lookup_expr(&goal_expr)
        .map(|gid| runner.egraph.find(gid) == root_id)
        .unwrap_or(false);
    let matched = goal_in_class || best_expr.to_string().trim() == goal_expr.to_string().trim();

    let total_nodes = runner.egraph.total_number_of_nodes();
    let total_classes = runner.egraph.number_of_classes();
    let iterations = runner.iterations.len();
    let wall_time_ms = elapsed.as_secs_f64() * 1000.0;
    let runner_time_ms = runner.iterations.iter().map(|i| i.total_time).sum::<f64>() * 1000.0;

    for (i, iter) in runner.iterations.iter().enumerate() {
        eprintln!(
            "Iter {}: nodes={}, classes={}, applied={:?}",
            i, iter.egraph_nodes, iter.egraph_classes, iter.applied
        );
    }

    eprintln!(
        "DEBUG: stop_reason = {:?}, iterations = {}, best_expr = {}",
        runner.stop_reason, iterations, best_expr
    );

    println!(
        "{{\"n\": {}, \"variant\": \"{}\", \"matched\": {}, \"nodes\": {}, \"classes\": {}, \"iterations\": {}, \"runner_time_ms\": {:.4}, \"wall_time_ms\": {:.4}}}",
        n, variant, matched, total_nodes, total_classes, iterations, runner_time_ms, wall_time_ms
    );
}
