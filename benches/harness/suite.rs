use criterion::Criterion;
use dull_lang::ExecutionStats;
use dull_lang::engine::compile_dull_program;
use egg::{Extractor, RecExpr, Rewrite, Runner, SymbolLang};
use std::fs;
use std::hint::black_box;
use std::time::Duration;

use super::printer::{print_comparison_table, print_optimal_expressions, print_suite_summary};
use super::reporter::{copy_current_reports, generate_case_report, generate_suite_report};
use super::types::{
    BenchCaseResult, BenchConfig, BenchSuiteLimits, CaseEvaluation, EGraphBenchCase, EstimatesJson,
    SuiteResult, TilingCost,
};
use super::visualiser::{collect_case_visualisations, project_root};

/// Scheduler choice from BenchSuiteLimits
trait WithSchedulerFrom {
    fn with_scheduler_from(self, limits: BenchSuiteLimits) -> Self;
}

impl WithSchedulerFrom for Runner<SymbolLang, ()> {
    fn with_scheduler_from(self, limits: BenchSuiteLimits) -> Self {
        if limits.simple_scheduler {
            self.with_scheduler(egg::SimpleScheduler)
        } else {
            self
        }
    }
}

/// Benchmark suite with a Dull program, egg rules and cases
pub trait BenchSuite {
    /// Name of the suite
    fn name(&self) -> &'static str;

    /// Dull program used for all cases
    fn dull_source(&self) -> &'static str;

    /// Egg rewrites for the baseline
    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>>;

    /// Cases of the suite
    fn cases(&self) -> Vec<EGraphBenchCase<'static>>;

    /// Time, node and iteration limits
    fn limits(&self) -> BenchSuiteLimits {
        BenchSuiteLimits::default()
    }

    /// Criterion configuration
    fn bench_config(&self) -> BenchConfig {
        BenchConfig::default()
    }

    /// Runs all cases
    fn run(&self, c: &mut Criterion) -> SuiteResult<'static> {
        let cases = self.cases();
        self.run_cases(c, cases)
    }

    fn run_cases(
        &self,
        c: &mut Criterion,
        cases: Vec<EGraphBenchCase<'static>>,
    ) -> SuiteResult<'static> {
        let name = self.name();
        let dull_source = self.dull_source();
        let egg_rules = self.egg_rules();
        let limits = self.limits();
        let config = self.bench_config();

        copy_current_reports();
        print_suite_header(name, cases.len(), limits.time_limit);

        let default_dull_rw = compile_dull_program(name, dull_source);
        let mut results = Vec::with_capacity(cases.len());

        for case in &cases {
            let case_res = run_case(name, case, &egg_rules, &default_dull_rw, limits, config, c);
            results.push(case_res);
        }

        print_suite_summary(name, &results);
        generate_suite_report(name, dull_source, &results);

        SuiteResult {
            name,
            dull_source,
            cases: results,
        }
    }
}

/// Parsed start term and rules of a case
pub struct PreparedCase<'a> {
    pub start_expr: RecExpr<SymbolLang>,
    pub egg_rules: &'a [Rewrite<SymbolLang, ()>],
    pub dull_rules: Vec<Rewrite<SymbolLang, ()>>,
}

impl<'a> PreparedCase<'a> {
    pub fn prepare(
        case: &'a EGraphBenchCase<'a>,
        default_egg_rules: &'a [Rewrite<SymbolLang, ()>],
        default_dull_rw: &Rewrite<SymbolLang, ()>,
    ) -> Self {
        let start_expr: RecExpr<SymbolLang> = case.input_expr_str.parse().unwrap_or_else(|e| {
            panic!(
                "Failed to parse input expr '{}': {}",
                case.input_expr_str, e
            )
        });

        let egg_rules = if let Some(ref custom_egg) = case.egg_rules {
            custom_egg.as_slice()
        } else {
            default_egg_rules
        };

        let dull_rules = if let Some(custom_dull_src) = case.dull_source {
            vec![compile_dull_program(case.name, custom_dull_src)]
        } else {
            vec![default_dull_rw.clone()]
        };

        Self {
            start_expr,
            egg_rules,
            dull_rules,
        }
    }
}

/// Runs egg and Dull on one case
pub fn evaluate_case(
    case: &EGraphBenchCase<'_>,
    prepared: &PreparedCase<'_>,
    limits: BenchSuiteLimits,
) -> (
    Runner<SymbolLang, ()>,
    Runner<SymbolLang, ()>,
    CaseEvaluation,
) {
    let case_start = std::time::Instant::now();
    let case_deadline = case_start + limits.time_limit;

    let pure_runner = Runner::default()
        .with_time_limit(limits.time_limit)
        .with_node_limit(limits.node_limit)
        .with_iter_limit(limits.iter_limit)
        .with_scheduler_from(limits)
        .with_expr(&prepared.start_expr)
        .run(prepared.egg_rules);

    let pure_root = pure_runner.roots.first().copied().unwrap();
    let (pure_cost, pure_best) =
        Extractor::new(&pure_runner.egraph, TilingCost).find_best(pure_root);
    let pure_best_str = pure_best.to_string();

    let pure_stats = ExecutionStats {
        total_nodes: pure_runner.egraph.total_number_of_nodes(),
        total_classes: pure_runner.egraph.number_of_classes(),
        iterations: pure_runner.iterations.len(),
    };

    let pure_match = case.expected_expr_str.map(|exp_str| {
        exp_str
            .parse::<RecExpr<SymbolLang>>()
            .ok()
            .and_then(|exp| pure_runner.egraph.lookup_expr(&exp))
            .map(|id| pure_runner.egraph.find(id) == pure_runner.egraph.find(pure_root))
            .unwrap_or(false)
            || pure_best_str.trim() == exp_str.trim()
    });

    // dull gets the remaining time
    let elapsed = case_start.elapsed();
    let remaining = limits.time_limit.saturating_sub(elapsed);
    dull_lang::engine::set_execution_deadline(Some(case_deadline));

    let goal_expr = case
        .expected_expr_str
        .and_then(|s| s.parse::<RecExpr<SymbolLang>>().ok());

    let mut dull_runner = Runner::default()
        .with_time_limit(remaining)
        .with_node_limit(limits.node_limit)
        .with_iter_limit(limits.iter_limit)
        .with_scheduler_from(limits)
        .with_expr(&prepared.start_expr);

    if let Some(goal) = goal_expr.clone() {
        dull_runner = dull_runner.with_hook(move |runner| {
            if let Some(root) = runner.roots.first().copied() {
                if let Some(gid) = runner.egraph.lookup_expr(&goal) {
                    if runner.egraph.find(gid) == runner.egraph.find(root) {
                        return Err("Done".to_string());
                    }
                }
            }
            Ok(())
        });
    }
    let dull_runner = dull_runner.run(&prepared.dull_rules);

    dull_lang::engine::set_execution_deadline(None);

    let dull_root = dull_runner.roots.first().copied().unwrap();
    let (dull_cost, dull_best) =
        Extractor::new(&dull_runner.egraph, TilingCost).find_best(dull_root);
    let dull_best_str = dull_best.to_string();

    let dull_stats = ExecutionStats {
        total_nodes: dull_runner.egraph.total_number_of_nodes(),
        total_classes: dull_runner.egraph.number_of_classes(),
        iterations: dull_runner.iterations.len(),
    };

    let dull_match = case.expected_expr_str.map(|exp_str| {
        exp_str
            .parse::<RecExpr<SymbolLang>>()
            .ok()
            .and_then(|exp| dull_runner.egraph.lookup_expr(&exp))
            .map(|id| dull_runner.egraph.find(id) == dull_runner.egraph.find(dull_root))
            .unwrap_or(false)
            || dull_best_str.trim() == exp_str.trim()
    });

    let (strategy_best, strategy_cost, strategy_match, strategy_steps_applied) =
        (None, None, None, None);

    let eval = CaseEvaluation {
        pure_best: pure_best_str,
        pure_cost,
        pure_match,
        pure_stats,

        strategy_best,
        strategy_cost,
        strategy_match,
        strategy_steps_applied,

        dull_best: dull_best_str,
        dull_cost,
        dull_match,
        dull_stats,
    };

    (pure_runner, dull_runner, eval)
}

/// Criterion measurement for egg and Dull
pub fn benchmark_case(
    c: &mut Criterion,
    case: &EGraphBenchCase<'static>,
    prepared: &PreparedCase<'_>,
    limits: BenchSuiteLimits,
    config: BenchConfig,
) {
    let mut group = c.benchmark_group(case.name);
    group.measurement_time(config.measurement_time);
    group.warm_up_time(config.warm_up_time);
    group.sample_size(config.sample_size);

    let goal_expr = case
        .expected_expr_str
        .and_then(|s| s.parse::<RecExpr<SymbolLang>>().ok());
    let goal_for_pure = goal_expr.clone();
    group.bench_function("pure_egg", |b| {
        b.iter(|| {
            let mut runner = Runner::default()
                .with_time_limit(limits.time_limit)
                .with_node_limit(limits.node_limit)
                .with_iter_limit(limits.iter_limit)
        .with_scheduler_from(limits)
                .with_expr(black_box(&prepared.start_expr));
            if let Some(goal) = goal_for_pure.clone() {
                runner = runner.with_hook(move |r| {
                    if let Some(root) = r.roots.first().copied() {
                        if let Some(gid) = r.egraph.lookup_expr(&goal) {
                            if r.egraph.find(gid) == r.egraph.find(root) {
                                return Err("Done".to_string());
                            }
                        }
                    }
                    Ok(())
                });
            }
            runner.run(prepared.egg_rules)
        })
    });
    let goal_for_dull = goal_expr.clone();
    group.bench_function("dull", |b| {
        b.iter(|| {
            let mut runner = Runner::default()
                .with_time_limit(limits.time_limit)
                .with_node_limit(limits.node_limit)
                .with_iter_limit(limits.iter_limit)
        .with_scheduler_from(limits)
                .with_expr(black_box(&prepared.start_expr));
            if let Some(goal) = goal_for_dull.clone() {
                runner = runner.with_hook(move |r| {
                    if let Some(root) = r.roots.first().copied() {
                        if let Some(gid) = r.egraph.lookup_expr(&goal) {
                            if r.egraph.find(gid) == r.egraph.find(root) {
                                return Err("Done".to_string());
                            }
                        }
                    }
                    Ok(())
                });
            }
            runner.run(black_box(&prepared.dull_rules))
        })
    });
    group.finish();
}

/// Loads criterion estimates of a case
pub fn load_estimates(case_name: &str, engine: &str) -> Option<EstimatesJson> {
    let path = project_root()
        .join("target")
        .join("criterion")
        .join(case_name)
        .join(engine)
        .join("new")
        .join("estimates.json");

    let content = fs::read_to_string(&path).ok()?;
    match serde_json::from_str::<EstimatesJson>(&content) {
        Ok(est) => Some(est),
        Err(e) => {
            eprintln!(
                "[WARN] Failed to deserialize estimates at {}: {}",
                path.display(),
                e
            );
            None
        }
    }
}

/// Evaluates, benchmarks and reports one case
pub fn run_case(
    suite_name: &str,
    case: &EGraphBenchCase<'static>,
    default_egg_rules: &[Rewrite<SymbolLang, ()>],
    default_dull_rw: &Rewrite<SymbolLang, ()>,
    limits: BenchSuiteLimits,
    config: BenchConfig,
    c: &mut Criterion,
) -> BenchCaseResult {
    let case_start = std::time::Instant::now();
    let prepared = PreparedCase::prepare(case, default_egg_rules, default_dull_rw);
    let (pure_runner, dull_runner, eval) = evaluate_case(case, &prepared, limits);

    print_comparison_table(case.name, &eval);
    print_optimal_expressions(case.name, &eval, case.expected_expr_str);

    let pure_timed_out = matches!(pure_runner.stop_reason, Some(egg::StopReason::TimeLimit(_)));
    let dull_timed_out = matches!(dull_runner.stop_reason, Some(egg::StopReason::TimeLimit(_)));
    let total_elapsed = case_start.elapsed();

    // skip criterion if the case already hit the time limit
    if pure_timed_out || dull_timed_out || total_elapsed >= limits.time_limit {
        println!(
            "[INFO] Skipping Criterion benchmarking for case '{}' because execution reached timeout cap (took {:?} with limit {:?}, pure_timeout={}, dull_timeout={})",
            case.name, total_elapsed, limits.time_limit, pure_timed_out, dull_timed_out
        );
    } else {
        benchmark_case(c, case, &prepared, limits, config);
    }

    let visuals = collect_case_visualisations(
        suite_name,
        case.name,
        case.input_expr_str,
        case.expected_expr_str,
        &pure_runner.egraph,
        &dull_runner.egraph,
    );

    let pure_est = load_estimates(case.name, "pure_egg");
    let strategy_est = load_estimates(case.name, "strategy");
    let dull_est = load_estimates(case.name, "dull");

    let case_res = BenchCaseResult::new(
        case.name,
        case.input_expr_str,
        case.expected_expr_str,
        eval,
        pure_est,
        strategy_est,
        dull_est,
        visuals,
    );

    generate_case_report(suite_name, &case_res);
    case_res
}

/// Prints the suite header
pub fn print_suite_header(name: &str, total_cases: usize, timeout: Duration) {
    println!("\n========================================================");
    println!("  RUNNING BENCHMARK SUITE: {}", name);
    println!("  Total Cases: {}", total_cases);
    println!("  Timeout: {:?}", timeout);
    println!("========================================================\n");
}
