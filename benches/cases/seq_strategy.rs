use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang};

pub struct SeqStrategySuite;

impl BenchSuite for SeqStrategySuite {
    fn name(&self) -> &'static str {
        "Seq-Strategy"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/random/strategies/seq_strategy.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected("seq-simple", "(Add 0 10.3)", "10.3"),
            EGraphBenchCase::with_expected("seq-simple2", "(Mul 1 4)", "4"),
            EGraphBenchCase::with_expected(
                "seq-double-neg-add-zero",
                "(Add (Neg 0) (Neg (Neg x)))",
                "x",
            ),
        ]
    }
}
