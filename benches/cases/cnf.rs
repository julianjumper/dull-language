use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang, rewrite};

pub struct CnfSuite;

impl BenchSuite for CnfSuite {
    fn name(&self) -> &'static str {
        "cnf"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/cnf.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![
            rewrite!("double-neg"; "(Not (Not ?a))" => "?a"),
            rewrite!("or-not-a"; "(Or (Not ?a) ?a)" => "True"),
            rewrite!("or-a-not"; "(Or ?a (Not ?a))" => "True"),
            rewrite!("and-true-left"; "(And True ?b)" => "?b"),
            rewrite!("and-true-right"; "(And ?a True)" => "?a"),
            rewrite!("demorgan-and"; "(Not (And ?a ?b))" => "(Or (Not ?a) (Not ?b))"),
            rewrite!("demorgan-or"; "(Not (Or ?a ?b))" => "(And (Not ?a) (Not ?b))"),
            rewrite!("distribute-or-and-right"; "(Or ?a (And ?b ?c))" => "(And (Or ?a ?b) (Or ?a ?c))"),
            rewrite!("distribute-or-and-left"; "(Or (And ?b ?c) ?a)" => "(And (Or ?b ?a) (Or ?c ?a))"),
        ]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            // simple
            EGraphBenchCase::with_expected(
                "cnf_simple",
                "(Not (And (p (Or q r)))",
                "(Or (Not p) (Not r))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_simple_double_negation",
                "(Not (Not (Not (Not a))))",
                "a",
            ),
            EGraphBenchCase::with_expected(
                "cnf_simple_demorgan",
                "(Not (And a b))",
                "(Or (Not a) (Not b))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_simple_tautology",
                "(And (Or a (Not a)) (Or (Not b) b))",
                "True",
            ),
            EGraphBenchCase::with_expected(
                "cnf_simple_distribute",
                "(Or a (And b c))",
                "(And (Or a b) (Or a c))",
            ),
            // medium
            EGraphBenchCase::with_expected(
                "cnf_medium_normalization",
                "(Not (And a (Or (Not a) b)))",
                "(Or (Not a) (Not b))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_medium_nested_demorgan",
                "(Not (And (Or a b) (Not (And c d))))",
                "(And (And (Or (Not a) c) (Or (Not a) d)) (And (Or (Not b) c) (Or (Not b) d)))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_medium_distribute_nested",
                "(Or (And a b) (And c d))",
                "(And (And (Or a c) (Or a d)) (And (Or b c) (Or b d)))",
            ),
            // complex
            EGraphBenchCase::with_expected(
                "cnf_hard_deep_tree",
                "(Not (Or (And (Not a) (Or b c)) (Not (And d (Not e)))))",
                "(And (And (Or a (Not b)) (Or a (Not c))) (And d (Not e)))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_hard_3way_distribution",
                "(Or (And a b) (Or (And c d) (And e f)))",
                "(And (And (And (Or a (Or c e)) (Or b (Or c e))) (And (Or a (Or d e)) (Or b (Or d e)))) (And (And (Or a (Or c f)) (Or b (Or c f))) (And (Or a (Or d f)) (Or b (Or d f)))))",
            ),
            EGraphBenchCase::with_expected(
                "cnf_hard_complex_4var",
                "(Not (And (Or (Not (And a b)) c) (Not (And (Or d a) (Not b)))))",
                "(And (And (And (And (Or a (Or d a)) (Or a (Or (Not b) a))) (And (Or b (Or d a)) (Or b (Or (Not b) a)))) (And (Or (Not c) (Or d a)) (Or (Not c) (Or (Not b) a)))) (And (And (And (Or a (Or d (Not b))) (Or a (Or (Not b) (Not b)))) (And (Or b (Or d (Not b))) (Or b (Or (Not b) (Not b))))) (And (Or (Not c) (Or d (Not b))) (Or (Not c) (Or (Not b) (Not b))))))",
            ),
        ]
    }
}
