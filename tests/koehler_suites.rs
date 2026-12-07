use dull_lang::engine::compile_dull_program;
use egg::{RecExpr, Runner, SymbolLang};
use std::str::FromStr;

#[test]
fn test_koehler_extraction_debruijn_compiles_and_runs() {
    let code = include_str!("../benches/cases/dull_programs/random/koehler.dull");
    let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("koehler-extraction-debruijn", code);
    let mut runner: Runner<SymbolLang, ()> = Runner::new(());

    // seven compositions
    let expression = "(App (Lam (App (Lam (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (App (App (Var (S Z)) (Var Z)) (Var Z)))))))) (Lam (App inc (Var Z))))) (Lam (Lam (Lam (App (Var (S (S Z))) (App (Var (S Z)) (Var Z)))))))";
    let expr = runner.egraph.add_expr(&RecExpr::from_str(expression).unwrap());
    let expected = "(Lam (App inc (App inc (App inc (App inc (App inc (App inc (App inc (Var Z)))))))))";
    let expected_expr = runner.egraph.add_expr(&RecExpr::from_str(expected).unwrap());

    let runner = runner.with_iter_limit(50).run(&[rw]);
    let expr_root = runner.egraph.find(expr);
    let arg_root = runner.egraph.find(expected_expr);
    assert_eq!(expr_root, arg_root);
}

#[test]
fn test_koehler_explicit_name_clean() {
    let code = r#"
        fn main(term) {
            match term {
                App(Lam(v, body), e) => Let(v, e, body),
                Let(v, e, App(a, b)) => App(Let(v, e, a), Let(v, e, b)),
                Let(v, e, Lam(y, body)) => match Pair(v, y) {
                    Pair(same, same) => Lam(y, body),
                    _ => Lam(y, Let(v, e, body)),
                },
                Let(v, e, Var(x)) => match Pair(v, x) {
                    Pair(same, same) => e,
                    _ => Var(x),
                },
                _ => term,
            }
        }
    "#;
    let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("koehler-explicit-name-clean", code);
    let mut runner: Runner<SymbolLang, ()> = Runner::new(());

    // seven compositions, named
    let expression = "(App (Lam compose (App (Lam add1 (App (App (Var compose) (Var add1)) (App (App (Var compose) (Var add1)) (App (App (Var compose) (Var add1)) (App (App (Var compose) (Var add1)) (App (App (Var compose) (Var add1)) (App (App (Var compose) (Var add1)) (Var add1)))))))) (Lam y (App (Var inc) (Var y))))) (Lam f (Lam g (Lam x (App (Var f) (App (Var g) (Var x)))))))";
    let expr = runner.egraph.add_expr(&RecExpr::from_str(expression).unwrap());
    let expected = "(Lam x (App (Var inc) (App (Var inc) (App (Var inc) (App (Var inc) (App (Var inc) (App (Var inc) (App (Var inc) (Var x)))))))))";
    let expected_expr = runner.egraph.add_expr(&RecExpr::from_str(expected).unwrap());

    let runner = runner.with_iter_limit(30).run(&[rw]);
    let expr_root = runner.egraph.find(expr);
    let arg_root = runner.egraph.find(expected_expr);
    assert_eq!(expr_root, arg_root);
}
