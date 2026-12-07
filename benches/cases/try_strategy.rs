use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang};

pub struct TryStrategySuite;

impl BenchSuite for TryStrategySuite {
    fn name(&self) -> &'static str {
        "Try-Strategy"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/random/strategies/try_strategy.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected("try-simple", "(Add x 0.3)", "(Add x 0.3)"),
            EGraphBenchCase::with_expected("try-simple2", "(Add x 0.0)", "x"),
        ]
    }
}
