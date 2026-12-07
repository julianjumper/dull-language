// sources:
// - GEMM: https://github.com/MatthiasJReisinger/PolyBenchC-4.2.1/blob/master/linear-algebra/blas/gemm/gemm.c
// - 2MM:  https://github.com/MatthiasJReisinger/PolyBenchC-4.2.1/blob/master/linear-algebra/kernels/2mm/2mm.c
// - Jacobi-1D: https://github.com/MatthiasJReisinger/PolyBenchC-4.2.1/blob/master/stencils/jacobi-1d/jacobi-1d.c
// - Jacobi-2D: https://github.com/MatthiasJReisinger/PolyBenchC-4.2.1/blob/master/stencils/jacobi-2d/jacobi-2d.c
use crate::harness::{BenchSuite, EGraphBenchCase};
use egg::{Rewrite, SymbolLang, rewrite};

/// PolyBench suite
pub struct PolyBenchSuite;

impl BenchSuite for PolyBenchSuite {
    fn name(&self) -> &'static str {
        "polybench"
    }

    fn dull_source(&self) -> &'static str {
        include_str!("./dull_programs/polybench.dull")
    }

    fn egg_rules(&self) -> Vec<Rewrite<SymbolLang, ()>> {
        vec![
            // rise primitives
            rewrite!("split-join"; "?xs" => "(Join (Split (Tile N) ?xs))"),
            rewrite!("map-fusion"; "(Map ?f (Map ?g ?xs))" => "(Map (Lam (App ?f (App ?g (Var Z)))) ?xs)"),
            rewrite!("transpose-transpose"; "(Transpose (Transpose ?xss))" => "?xss"),
            rewrite!("transpose-map-map"; "(Transpose (Map (Lam (Map ?f (Var Z))) ?xss))" => "(Map (Lam (Map ?f (Var Z))) (Transpose ?xss))"),
            // gemm
            rewrite!("gemm-tile-2d"; "(Gemm ?a ?b)" => "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile M) (Transpose ?b)))))) (Split (Tile N) ?a)))"),
            rewrite!("tile-gemm-3d-trigger"; "(TileGemm3D (Gemm ?a ?b) ?tx ?ty ?tk)" => "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Join (Map (Lam (Gemm (Var (S Z)) (Var Z))) (Split ?tk (Var Z)))))) (Split ?ty (Transpose ?b)))))) (Split ?tx ?a)))"),
            // 2mm
            rewrite!("twomm-tile"; "(TwoMM ?a ?b ?c)" => "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile P) (Transpose ?c)))))) (Split (Tile M) (Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile K) (Transpose ?b)))))) (Split (Tile N) ?a))))))"),
            // jacobi-1d
            rewrite!("jacobi1d-tile"; "(Jacobi1D ?xs)" => "(Join (Map (Lam (Map (Lam (Stencil1D (Var Z))) (Slide (Size Three) (Step One) (Var Z)))) (Split (Tile N) ?xs)))"),
            // jacobi-2d
            rewrite!("jacobi2d-tile"; "(Jacobi2D ?xss)" => "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Map (Lam (Stencil2D (Var Z))) (Var Z)))) (Split (Tile M) (Var Z)))))) (Split (Tile N) (Slide2D ?xss))))"),
        ]
    }

    fn cases(&self) -> Vec<EGraphBenchCase<'static>> {
        vec![
            EGraphBenchCase::with_expected(
                "polybench_gemm_2d",
                "(Gemm a b)",
                "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile M) (Transpose b)))))) (Split (Tile N) a)))",
            ),

            EGraphBenchCase::with_expected(
                "polybench_gemm_3d",
                "(TileGemm3D (Gemm a b) (Tile N) (Tile M) (Tile K))",
                "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Join (Map (Lam (Gemm (Var (S Z)) (Var Z))) (Split (Tile K) (Var Z)))))) (Split (Tile M) (Transpose b)))))) (Split (Tile N) a)))",
            ),

            EGraphBenchCase::with_expected(
                "polybench_2mm_fusion",
                "(TwoMM a b c)",
                "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile P) (Transpose c)))))) (Split (Tile M) (Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Gemm (Var (S Z)) (Var Z)))) (Split (Tile K) (Transpose b)))))) (Split (Tile N) a))))))",
            ),

            EGraphBenchCase::with_expected(
                "polybench_jacobi_1d",
                "(Jacobi1D xs)",
                "(Join (Map (Lam (Map (Lam (Stencil1D (Var Z))) (Slide (Size Three) (Step One) (Var Z)))) (Split (Tile N) xs)))",
            ),

            EGraphBenchCase::with_expected(
                "polybench_jacobi_2d",
                "(Jacobi2D xss)",
                "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Map (Lam (Stencil2D (Var Z))) (Var Z)))) (Split (Tile M) (Var Z)))))) (Split (Tile N) (Slide2D xss))))",
            ),
        ]
    }
}
