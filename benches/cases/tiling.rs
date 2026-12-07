use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{rewrite, Rewrite, SymbolLang};

/// Loop tiling suite
pub struct IdiomaticTilingSuite;

impl BenchSuite for IdiomaticTilingSuite {
    fn name(&self) -> &'static str {
        "idiomatic_tiling"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/tiling.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![
            rewrite!("o-assoc1"; "(O (O ?f ?g) ?h)" => "(O ?f (O ?g ?h))"),
            rewrite!("o-assoc2"; "(O ?f (O ?g ?h))" => "(O (O ?f ?g) ?h)"),
            rewrite!("map-fission"; "(M ?n (O ?f ?g))" => "(O (M ?n ?f) (M ?n ?g))"),
            rewrite!("transpose-maps"; "(M ?n1 (M ?n2 ?f))" => "(O T (O (M ?n2 (M ?n1 ?f)) T))"),
            rewrite!("split-map"; "(M (Mul ?n1 ?n2) ?f)" => "(O J (O (M ?n1 (M ?n2 ?f)) (S ?n2)))"),
        ]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected(
                "idiomatic_tile_1d",
                "(M (Mul n1 N32) f)",
                "(O J (O (M n1 (M N32 f)) (S N32)))",
            ),
            EGraphBenchCase::with_expected(
                "idiomatic_tile_2d",
                "(M (Mul n1 N32) (M (Mul n2 N32) f))",
                "(O (O (O (O (M (Mul n1 N32) J) J) (M n1 T)) (O (M n1 (M n2 (M N32 (M N32 f)))) (M n1 T))) (O (M n1 (M N32 (S N32))) (S N32)))",
            ),
            EGraphBenchCase::with_expected(
                "idiomatic_tile_3d",
                "(M (Mul n1 N32) (M (Mul n2 N32) (M (Mul n3 N32) f)))",
                "(O (O (O (O (O (M (Mul n1 N32) (M (Mul n2 N32) J)) J) (M n1 (M n2 T))) (O (M n1 (M n2 (M n3 (M N32 (M N32 (M N32 f)))))) (M n1 (M n2 T)))) (O (M n1 (M n2 (M N32 (M N32 (S N32))))) (S N32))) (S N32))",
            ),
        ]
    }
}
