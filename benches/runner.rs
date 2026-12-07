mod cases;
mod harness;

use cases::{
    BetaReductionSuite, CnfSuite, GuidedEqSatSuite, IdiomaticTilingSuite,
    KoehlerExplicitDeBruijnSuite, KoehlerSuite, LChoiceStrategySuite, SeqStrategySuite,
    TryStrategySuite,
};
use criterion::{Criterion, criterion_group, criterion_main};
use harness::{BenchSuite, generate_global_summary_report};

use crate::{cases::RepeatStrategySuite, harness::types::SuiteResult};

fn run_all_benchmarks(c: &mut Criterion) -> Vec<SuiteResult<'static>> {
    let suites: [&dyn BenchSuite; 5] = [
        &CnfSuite,
        &BetaReductionSuite,
        &KoehlerSuite,
        &GuidedEqSatSuite,
        &IdiomaticTilingSuite,
    ];
    let results: Vec<_> = suites.iter().map(|s| s.run(c)).collect();
    results
}

fn run_small_set(c: &mut Criterion) -> Vec<SuiteResult<'static>> {
    let suite: &dyn BenchSuite = &CnfSuite;
    let subset_size: usize = 3;
    let mut subset: Vec<harness::EGraphBenchCase<'_>> = suite.cases().to_vec();
    subset.truncate(subset_size);
    let result: SuiteResult<'_> = suite.run_cases(c, subset);
    vec![result]
}

fn run_benchmarks(c: &mut Criterion) {
    let mode = std::env::var("BENCH_MODE").unwrap_or_else(|_| "full".to_string());
    let results: Vec<SuiteResult<'static>>;
    match mode.as_str() {
        "small" => {
            results = run_small_set(c);
        }
        "cnf" => {
            results = vec![CnfSuite.run(c)];
        }
        "beta_reduction" => {
            let all_cases = BetaReductionSuite.cases();
            let filter = std::env::args().skip(1).find(|arg| !arg.starts_with('-'));
            let cases = match filter {
                Some(target) => all_cases
                    .into_iter()
                    .filter(|case| case.name.contains(target.as_str()))
                    .collect(),
                None => all_cases,
            };
            results = vec![BetaReductionSuite.run_cases(c, cases)];
        }
        "koehler" => {
            results = vec![KoehlerSuite.run(c)];
        }
        "koehler_explicit_debruijn" => {
            results = vec![KoehlerExplicitDeBruijnSuite.run(c)];
        }
        "koehler_all" => {
            results = vec![
                KoehlerSuite.run(c),
                KoehlerExplicitDeBruijnSuite.run(c),
            ];
        }
        "guided_eqsat" => {
            results = vec![GuidedEqSatSuite.run(c)];
        }
        "idiomatic_tiling" => {
            results = vec![IdiomaticTilingSuite.run(c)];
        }
        "strategy" => {
            results = vec![
                LChoiceStrategySuite.run(c),
                SeqStrategySuite.run(c),
                TryStrategySuite.run(c),
                RepeatStrategySuite.run(c),
            ];
        }
        _ => {
            results = run_all_benchmarks(c);
        }
    }
    generate_global_summary_report(&results);
}

criterion_group!(benches, run_benchmarks);
criterion_main!(benches);
