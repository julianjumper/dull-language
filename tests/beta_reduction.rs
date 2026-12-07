use dull_lang::engine::compile_dull_program;
use egg::{EGraph, Runner, SymbolLang};
use std::fs;

fn save_egraph_images(
    pre_egraph: &EGraph<SymbolLang, ()>,
    post_runner: &Runner<SymbolLang, ()>,
    expected_egraph: &EGraph<SymbolLang, ()>,
    test_name: &str,
) {
    let dir = "egraph_images";
    fs::create_dir_all(dir).expect("Failed to create egraph_images directory");

    let pre_path = format!("{}/{}_pre.png", dir, test_name);
    let post_path = format!("{}/{}_post.png", dir, test_name);
    let expected_path = format!("{}/{}_expected.png", dir, test_name);

    let post_dot = post_runner.egraph.dot().to_string();
    let expected_dot = expected_egraph.dot().to_string();

    if post_dot != expected_dot {
        println!("=== DIFF FOR TEST: {} ===", test_name);
        println!("--- POST DOT ---\n{}", post_dot);
        println!("--- EXPECTED DOT ---\n{}", expected_dot);
    } else {
        println!("=== TEST {} DOT STRINGS ARE IDENTICAL ===", test_name);
    }

    pre_egraph
        .dot()
        .to_png(&pre_path)
        .expect("Failed to render pre-execution e-graph PNG");
    post_runner
        .egraph
        .dot()
        .to_png(&post_path)
        .expect("Failed to render post-execution e-graph PNG");
    expected_egraph
        .dot()
        .to_png(&expected_path)
        .expect("Failed to render expected e-graph PNG");
}

/// (\x. x) a => a
#[test]
fn test_beta_reduction_identity() {
    let code = include_str!("../examples/beta_reduction.dull");
    let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("beta-reduction", code);

    let mut egraph = EGraph::<SymbolLang, ()>::default();

    let z = egraph.add(SymbolLang::leaf("Z"));
    let var_z = egraph.add(SymbolLang::new("Var", vec![z]));
    let lam = egraph.add(SymbolLang::new("Lam", vec![var_z]));
    let arg = egraph.add(SymbolLang::leaf("a"));
    let app = egraph.add(SymbolLang::new("App", vec![lam, arg]));

    // expected: input and output in one e-class
    let mut expected_egraph = egraph.clone();
    expected_egraph.union(app, arg);
    expected_egraph.rebuild();

    let runner = Runner::default().with_egraph(egraph.clone()).run(&[rw]);

    save_egraph_images(&egraph, &runner, &expected_egraph, "identity");

    let app_root = runner.egraph.find(app);
    let arg_root = runner.egraph.find(arg);

    assert_eq!(app_root, arg_root);
}

/// Church numeral two applied to identity and a
/// ((\f. \x. f (f x)) (\y. y)) a => a
#[test]
fn test_beta_reduction_church_two_identity() {
    let code = include_str!("../examples/beta_reduction.dull");
    let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("beta-reduction", code);

    let mut egraph = EGraph::<SymbolLang, ()>::default();

    let z = egraph.add(SymbolLang::leaf("Z"));
    let s_z = egraph.add(SymbolLang::new("S", vec![z]));

    // \f. \x. f (f x)
    let var_0 = egraph.add(SymbolLang::new("Var", vec![z])); // x (index 0)
    let var_1 = egraph.add(SymbolLang::new("Var", vec![s_z])); // f (index 1)
    let fx = egraph.add(SymbolLang::new("App", vec![var_1, var_0])); // f x
    let ffx = egraph.add(SymbolLang::new("App", vec![var_1, fx])); // f (f x)
    let lam_x = egraph.add(SymbolLang::new("Lam", vec![ffx])); // \x. f (f x)
    let c2 = egraph.add(SymbolLang::new("Lam", vec![lam_x]));

    let id_fn = egraph.add(SymbolLang::new("Lam", vec![var_0])); // \y. y

    let s_s_z = egraph.add(SymbolLang::new("S", vec![s_z]));
    let arg_a = egraph.add(SymbolLang::new("Var", vec![s_s_z]));

    let c2_i = egraph.add(SymbolLang::new("App", vec![c2, id_fn]));
    let expr = egraph.add(SymbolLang::new("App", vec![c2_i, arg_a]));

    // expected: input and output in one e-class
    let mut expected_egraph = egraph.clone();
    expected_egraph.union(expr, arg_a);
    expected_egraph.rebuild();

    let runner = Runner::default().with_egraph(egraph.clone()).run(&[rw]);

    save_egraph_images(&egraph, &runner, &expected_egraph, "church_two_identity");

    let expr_root = runner.egraph.find(expr);
    let arg_root = runner.egraph.find(arg_a);

    assert_eq!(expr_root, arg_root);
}
