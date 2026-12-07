use egg::{EGraph, RecExpr, SymbolLang};
use std::fs;
use std::path::{Path, PathBuf};

pub const MAX_SVG_NODES: usize = 500;

/// Root directory of the cargo project
pub fn project_root() -> PathBuf {
    PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap_or_else(|_| ".".into()))
}

/// Renders an e-graph to svg, returns the relative path
pub fn render_egraph_svg(
    egraph: &EGraph<SymbolLang, ()>,
    target_path: &Path,
    rel_path: String,
    max_nodes: usize,
) -> Option<String> {
    if egraph.total_number_of_nodes() <= max_nodes {
        if egraph.dot().to_svg(target_path).is_ok() {
            Some(rel_path)
        } else {
            None
        }
    } else {
        None
    }
}

/// Renders input and expected term as one e-class to svg
pub fn render_expected_egraph_svg(
    input_expr_str: &str,
    expected_expr_str: &str,
    target_path: &Path,
    rel_path: String,
    max_nodes: usize,
) -> Option<String> {
    let input_ast = input_expr_str.parse::<RecExpr<SymbolLang>>().ok()?;
    let expected_ast = expected_expr_str.parse::<RecExpr<SymbolLang>>().ok()?;

    let mut exp_egraph = EGraph::<SymbolLang, ()>::default();
    let input_root = exp_egraph.add_expr(&input_ast);
    let expected_root = exp_egraph.add_expr(&expected_ast);
    exp_egraph.union(input_root, expected_root);
    exp_egraph.rebuild();

    render_egraph_svg(&exp_egraph, target_path, rel_path, max_nodes)
}

/// Copies a file if it exists, returns the relative path
pub fn copy_if_exists(src: &Path, dest: &Path, rel_path: String) -> Option<String> {
    if src.exists() {
        fs::copy(src, dest).ok().map(|_| rel_path)
    } else {
        None
    }
}

pub use super::types::CaseVisuals;

/// Renders e-graphs and plots of a case
pub fn collect_case_visualisations(
    suite_name: &str,
    case_name: &str,
    input_expr_str: &str,
    expected_expr_str: Option<&str>,
    pure_egraph: &EGraph<SymbolLang, ()>,
    dull_egraph: &EGraph<SymbolLang, ()>,
) -> CaseVisuals {
    let root = project_root();
    let res_dir = root
        .join("report")
        .join("resources")
        .join(suite_name)
        .join(case_name);
    let egraphs_dir = res_dir.join("egraphs");
    let criterion_plots_dir = res_dir.join("criterion");

    let _ = fs::create_dir_all(&egraphs_dir);
    let _ = fs::create_dir_all(&criterion_plots_dir);

    // egraph svgs
    let pure_svg_path = egraphs_dir.join("pure_egg.svg");
    let dull_svg_path = egraphs_dir.join("dull.svg");
    let expected_svg_path = egraphs_dir.join("expected.svg");

    let pure_svg_rel = render_egraph_svg(
        pure_egraph,
        &pure_svg_path,
        format!(
            "resources/{}/{}/egraphs/pure_egg.svg",
            suite_name, case_name
        ),
        MAX_SVG_NODES,
    );

    let dull_svg_rel = render_egraph_svg(
        dull_egraph,
        &dull_svg_path,
        format!("resources/{}/{}/egraphs/dull.svg", suite_name, case_name),
        MAX_SVG_NODES,
    );

    let expected_svg_rel = if let Some(exp_str) = expected_expr_str {
        render_expected_egraph_svg(
            input_expr_str,
            exp_str,
            &expected_svg_path,
            format!(
                "resources/{}/{}/egraphs/expected.svg",
                suite_name, case_name
            ),
            MAX_SVG_NODES,
        )
    } else {
        None
    };

    // criterion plots
    let target_criterion = root.join("target").join("criterion").join(case_name);
    let rel_crit_dir = format!("resources/{}/{}/criterion", suite_name, case_name);

    let violin_rel = copy_if_exists(
        &target_criterion.join("report").join("violin.svg"),
        &criterion_plots_dir.join("violin.svg"),
        format!("{}/violin.svg", rel_crit_dir),
    );
    let pure_pdf_rel = copy_if_exists(
        &target_criterion
            .join("pure_egg")
            .join("report")
            .join("pdf.svg"),
        &criterion_plots_dir.join("pure_egg_pdf.svg"),
        format!("{}/pure_egg_pdf.svg", rel_crit_dir),
    );
    let pure_reg_rel = copy_if_exists(
        &target_criterion
            .join("pure_egg")
            .join("report")
            .join("regression.svg"),
        &criterion_plots_dir.join("pure_egg_regression.svg"),
        format!("{}/pure_egg_regression.svg", rel_crit_dir),
    );
    let dull_pdf_rel = copy_if_exists(
        &target_criterion.join("dull").join("report").join("pdf.svg"),
        &criterion_plots_dir.join("dull_pdf.svg"),
        format!("{}/dull_pdf.svg", rel_crit_dir),
    );
    let dull_reg_rel = copy_if_exists(
        &target_criterion
            .join("dull")
            .join("report")
            .join("regression.svg"),
        &criterion_plots_dir.join("dull_regression.svg"),
        format!("{}/dull_regression.svg", rel_crit_dir),
    );

    CaseVisuals {
        pure_svg_rel,
        dull_svg_rel,
        expected_svg_rel,
        violin_rel,
        pure_pdf_rel,
        pure_reg_rel,
        dull_pdf_rel,
        dull_reg_rel,
    }
}
