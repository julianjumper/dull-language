use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang};

pub struct LChoiceStrategySuite;

impl BenchSuite for LChoiceStrategySuite {
    fn name(&self) -> &'static str {
        "LChoice-Strategy"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/random/strategies/lchoice_strategy.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected("lchoice-not-fail", "(Mul 3 1)", "3"),
            EGraphBenchCase::with_expected("lchoice-fail-twist", "(Mul 1 4)", "4"),
            EGraphBenchCase::with_expected("lchoice-fail-fail", "(Mul 2 4)", "(Mul 2 4)"),
        ]
    }
}
