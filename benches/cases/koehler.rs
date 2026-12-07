use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang, rewrite};

pub struct KoehlerSuite;

impl BenchSuite for KoehlerSuite {
    fn name(&self) -> &'static str {
        "koehler"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/random/koehler_extraction_debruijn.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![
            // beta reduction, de bruijn with explicit substitution
            rewrite!("beta-reduce"; "(App (Lam ?body) ?arg)" => "(Sub ?body Z ?arg)"),
            rewrite!("sub-var"; "(Sub (Var ?n) ?k ?val)" => "(SubVar ?n ?k ?k ?val)"),
            rewrite!("sub-lam"; "(Sub (Lam ?body) ?k ?val)" => "(Lam (Sub ?body (S ?k) ?val))"),
            rewrite!("sub-app"; "(Sub (App ?e1 ?e2) ?k ?val)" => "(App (Sub ?e1 ?k ?val) (Sub ?e2 ?k ?val))"),
            rewrite!("subvar-cmp"; "(SubVar ?n ?k ?ok ?val)" => "(MatchCompare (Compare ?n ?k) ?n ?ok ?val)"),
            rewrite!("match-eq"; "(MatchCompare Eq ?n ?ok ?val)" => "(Shift ?val Z ?ok)"),
            rewrite!("match-lt"; "(MatchCompare Lt ?n ?ok ?val)" => "(Var ?n)"),
            rewrite!("match-gt"; "(MatchCompare Gt ?n ?ok ?val)" => "(Var (Dec ?n))"),
            rewrite!("cmp-zz"; "(Compare Z Z)" => "Eq"),
            rewrite!("cmp-zs"; "(Compare Z (S ?k))" => "Lt"),
            rewrite!("cmp-sz"; "(Compare (S ?n) Z)" => "Gt"),
            rewrite!("cmp-ss"; "(Compare (S ?n) (S ?k))" => "(Compare ?n ?k)"),
            rewrite!("dec-z"; "(Dec Z)" => "Z"),
            rewrite!("dec-s"; "(Dec (S ?n))" => "?n"),
            rewrite!("shift-var"; "(Shift (Var ?n) ?d ?c)" => "(ShiftVar ?n ?d ?c)"),
            rewrite!("shift-lam"; "(Shift (Lam ?body) ?d ?c)" => "(Lam (Shift ?body (S ?d) ?c))"),
            rewrite!("shift-app"; "(Shift (App ?e1 ?e2) ?d ?c)" => "(App (Shift ?e1 ?d ?c) (Shift ?e2 ?d ?c))"),
            rewrite!("shiftvar-cmp"; "(ShiftVar ?n ?d ?c)" => "(ShiftVarMatch (Compare ?n ?d) ?n ?c)"),
            rewrite!("shiftvarmatch-lt"; "(ShiftVarMatch Lt ?n ?c)" => "(Var ?n)"),
            rewrite!("shiftvarmatch-eq"; "(ShiftVarMatch Eq ?n ?c)" => "(Var (Add ?n ?c))"),
            rewrite!("shiftvarmatch-gt"; "(ShiftVarMatch Gt ?n ?c)" => "(Var (Add ?n ?c))"),
            rewrite!("add-z"; "(Add Z ?b)" => "?b"),
            rewrite!("add-s"; "(Add (S ?a) ?b)" => "(S (Add ?a ?b))"),
            // map fission and fusion
            rewrite!("map-fission-5";
                "(Map (Lam (App ?f5 (App ?f4 (App ?f3 (App ?f2 (App ?f1 (Var Z))))))) ?in)" =>
                "(Map (Lam (App ?f5 (App ?f4 (App ?f3 (Var Z))))) (Map (Lam (App ?f2 (App ?f1 (Var Z)))) ?in))"),
            rewrite!("map-fission-5-lam";
                "(Lam (Map (Lam (App ?f5 (App ?f4 (App ?f3 (App ?f2 (App ?f1 (Var Z))))))) (Var Z)))" =>
                "(Lam (Map (Lam (App ?f5 (App ?f4 (App ?f3 (Var Z))))) (Map (Lam (App ?f2 (App ?f1 (Var Z)))) (Var Z))))"),
            rewrite!("map-fission-5-lam-app";
                "(Map (Lam (App ?f5 (App ?f4 (App ?f3 (App ?f2 (App ?f1 (Var Z))))))) ?in)" =>
                "(Lam (Map (Lam (App ?f5 (App ?f4 (App ?f3 (Var Z))))) (Map (Lam (App ?f2 (App ?f1 (Var Z)))) (Var Z))))"),
            // binomial stencil separation
            rewrite!("separate-dot-vh";
                "(Dot (Join weights2d) (Join ?nbh))" =>
                "(Dot weightsH (Map (Lam (Dot weightsV (Var Z))) (Transpose ?nbh)))"),
            rewrite!("binomial-scanline";
                "(Map (Map (Lam (Dot (Join weights2d) (Join (Var Z))))) (Map Transpose (Slide (S (S (S Z))) (S Z) (Map (Slide (S (S (S Z))) (S Z)) ?input))))" =>
                "(Map (Lam (Map (Lam (Dot weightsH (Var Z))) (Slide (S (S (S Z))) (S Z) (Map (Lam (Dot weightsV (Var Z))) (Transpose (Var Z)))))) (Slide (S (S (S Z))) (S Z) ?input))"),
            rewrite!("binomial-scanline-dot";
                "(Map (Map (Lam (Dot weightsH (Map (Lam (Dot weightsV (Var Z))) (Transpose (Var Z)))))) (Map Transpose (Slide (S (S (S Z))) (S Z) (Map (Slide (S (S (S Z))) (S Z)) ?input))))" =>
                "(Map (Lam (Map (Lam (Dot weightsH (Var Z))) (Slide (S (S (S Z))) (S Z) (Map (Lam (Dot weightsV (Var Z))) (Transpose (Var Z)))))) (Slide (S (S (S Z))) (S Z) ?input))"),
        ]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            // seven composed successors
            EGraphBenchCase::with_expected(
                "koehler_reduction_7_compositions",
                "(App (Lam (App (Lam (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (Var Z)))))))) (Lam (App inc (Var Z))))) (Lam (Lam (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z)))))))",
                "(Lam (App inc (App inc (App inc (App inc (App inc (App inc (App inc (Var Z)))))))))",
            ),
            // map fission over five functions
            EGraphBenchCase::with_expected(
                "koehler_map_fission_5_functions",
                "(Map (Lam (App f5 (App f4 (App f3 (App f2 (App f1 (Var Z))))))) in)",
                "(Lam (Map (Lam (App f5 (App f4 (App f3 (Var Z))))) (Map (Lam (App f2 (App f1 (Var Z)))) (Var Z))))",
            ),
            // 2d stencil into two 1d stencils
            EGraphBenchCase::with_expected(
                "koehler_binomial_separation_2d",
                "(Map (Map (Lam (Dot (Join weights2d) (Join (Var Z))))) (Map Transpose (Slide (S (S (S Z))) (S Z) (Map (Slide (S (S (S Z))) (S Z)) input))))",
                "(Map (Lam (Map (Lam (Dot weightsH (Var Z))) (Slide (S (S (S Z))) (S Z) (Map (Lam (Dot weightsV (Var Z))) (Transpose (Var Z)))))) (Slide (S (S (S Z))) (S Z) input))",
            ),
        ]
    }
}
