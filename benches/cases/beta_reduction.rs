use crate::harness::{BenchSuite, BenchSuiteLimits, EGraphBenchCase};
use std::time::Duration;
use egg::{Rewrite, SymbolLang};

pub struct BetaReductionSuite;

impl BenchSuite for BetaReductionSuite {
    fn name(&self) -> &'static str {
        "beta_reduction"
    }

    /// Same limits and scheduler as egg-rise
    fn limits(&self) -> BenchSuiteLimits {
        BenchSuiteLimits {
            time_limit: Duration::from_secs(240),
            node_limit: 10_000_000,
            iter_limit: 50,
            simple_scheduler: true,
        }
    }

    /// Use explicit.dull for the explicit variant
    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/beta/extraction.dull")
    }

    /// No egg baseline, egg-rise is the reference
    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        // terms from egg-rise, translated with scripts/egg_rise_to_dull.py
        vec![
            // beta and eta
            EGraphBenchCase::with_expected("beta_reduction_identity", "(App (Lam (Var Z)) a)", "a"),
            EGraphBenchCase::with_expected(
                "beta_reduction_duplicate_arg",
                "(App (Lam (App (Var Z) (Var Z))) a)",
                "(App a a)",
            ),
            EGraphBenchCase::with_expected(
                "beta_reduction_church_two_identity",
                "(App (App (Lam (Lam (App (Var (S Z)) (App (Var (S Z)) (Var Z))))) (Lam (Var Z))) z)",
                "z",
            ),
            EGraphBenchCase::with_expected(
                "beta_reduction_skk_combinator",
                "(App (App (App (Lam (Lam (Lam (App (App (Var (S (S Z))) (Var Z)) (App (Var (S Z)) (Var Z)))))) (Lam (Lam (Var (S Z))))) (Lam (Lam (Var (S Z))))) z)",
                "z",
            ),
            // beta and eta, seven composed add1
            EGraphBenchCase::with_expected(
                "lambda-compose-many",
                "(App (Lam (App (Lam (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (Var Z)))))))) (Lam (App (App Add (Var Z)) 1)))) (Lam (Lam (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z)))))))",
                "(Lam (App (App Add (App (App Add (App (App Add (App (App Add (App (App Add (App (App Add (App (App Add (Var Z)) 1)) 1)) 1)) 1)) 1)) 1)) 1))",
            ),
            // beta, eta, map fusion and fission
            EGraphBenchCase::with_expected(
                "map-fission-fusion",
                "(Lam (Lam (Lam (Lam (Lam (App Map (Lam (App (Var (S Z)) (App (Var (S (S Z))) (App (Var (S (S (S Z)))) (App (Var (S (S (S (S Z))))) (App (Var (S (S (S (S (S Z)))))) (Var Z)))))))))))))",
                "(Lam (Lam (Lam (Lam (Lam (Lam (App (App Map (Lam (App (Var (S (S Z))) (App (Var (S (S (S Z)))) (App (Var (S (S (S (S Z))))) (Var Z)))))) (App (App Map (Lam (App (Var (S (S (S (S (S Z)))))) (App (Var (S (S (S (S (S (S Z))))))) (Var Z))))) (Var Z)))))))))",
            ),
            // beta, eta and scanline rules
            EGraphBenchCase::with_expected(
                "base-to-scanline",
                "(Lam (App (App Map (App Map (Lam (App (App (App Reduce Add) 0) (App (App Map (Lam (App (App Mul (App Fst (Var Z))) (App Snd (Var Z))))) (App (App Zip (App Join Weights2d)) (App Join (Var Z)))))))) (App (App Map Transpose) (App (App (App Slide 3) 1) (App (App Map (App (App Slide 3) 1)) (Var Z))))))",
                "(Lam (App (App Map (Lam (App (App Map (Lam (App (App (App Reduce Add) 0) (App (App Map (Lam (App (App Mul (App Fst (Var Z))) (App Snd (Var Z))))) (App (App Zip WeightsH) (Var Z)))))) (App (App (App Slide 3) 1) (App (App Map (Lam (App (App (App Reduce Add) 0) (App (App Map (Lam (App (App Mul (App Fst (Var Z))) (App Snd (Var Z))))) (App (App Zip WeightsV) (Var Z)))))) (App Transpose (Var Z))))))) (App (App (App Slide 3) 1) (Var Z))))",
            ),
        ]
    }
}
