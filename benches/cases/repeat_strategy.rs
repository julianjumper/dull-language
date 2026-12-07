use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang};

pub struct RepeatStrategySuite;

impl BenchSuite for RepeatStrategySuite {
    fn name(&self) -> &'static str {
        "Repeat-Strategy"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/random/strategies/repeat_strategy.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected("repeat-simple", "(Not (Not (Not (Not a))))", "a"),
            EGraphBenchCase::with_expected(
                "repeat-simple2",
                "(Not (Not (Not (Not (Not a)))))",
                "(Not a)",
            ),
        ]
    }
}
