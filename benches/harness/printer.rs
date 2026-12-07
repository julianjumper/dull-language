use super::types::{BenchCaseResult, CaseEvaluation, SuiteResult, format_ns};

/// Prints e-graph metrics of egg and Dull
pub fn print_comparison_table(name: &str, eval: &CaseEvaluation) {
    println!("\n=== {} Metrics Comparison ===", name);
    println!(
        "{:<16} | {:<8} | {:<8} | {:<10}",
        "Engine", "Nodes", "Classes", "Iterations"
    );
    println!("{:-<52}", "");
    println!(
        "{:<16} | {:<8} | {:<8} | {:<10}",
        "Pure Egg",
        eval.pure_stats.total_nodes,
        eval.pure_stats.total_classes,
        eval.pure_stats.iterations
    );

    if let Some(steps) = eval.strategy_steps_applied {
        println!(
            "{:<16} | {:<8} | {:<8} | {:<10}",
            "Strategy",
            eval.strategy_cost.unwrap_or(0),
            "-",
            format!("{} steps", steps)
        );
    }

    println!(
        "{:<16} | {:<8} | {:<8} | {:<10}",
        "Dull",
        eval.dull_stats.total_nodes,
        eval.dull_stats.total_classes,
        eval.dull_stats.iterations
    );
    println!("===============================================\n");
}

/// Prints extracted terms and whether they match the goal
pub fn print_optimal_expressions(
    name: &str,
    eval: &CaseEvaluation,
    expected_expr_str: Option<&str>,
) {
    println!("=== {} Extracted Optimal Expressions ===", name);
    println!(
        "Pure Egg Optimal:   {} (Cost: {})",
        eval.pure_best, eval.pure_cost
    );

    if let (Some(s_best), Some(s_cost)) = (&eval.strategy_best, eval.strategy_cost) {
        println!("Strategy:           {} (Cost: {})", s_best, s_cost);
    }

    println!(
        "Dull Optimal:       {} (Cost: {})",
        eval.dull_best, eval.dull_cost
    );

    if let Some(expected) = expected_expr_str {
        println!("Expected Optimal:   {}", expected);
        let pure_match = if eval.pure_match.unwrap_or(false) {
            "✔ MATCH"
        } else {
            "X MISMATCH"
        };
        let dull_match = if eval.dull_match.unwrap_or(false) {
            "✔ MATCH"
        } else {
            "X MISMATCH"
        };
        println!("Pure Egg Match:     {}", pure_match);
        if let Some(sm) = eval.strategy_match {
            let s_str = if sm { "✔ MATCH" } else { "X MISMATCH" };
            println!("Strategy Match:     {}", s_str);
        }

        println!("Dull Match:         {}", dull_match);
    }
    println!("===================================================\n");
}

/// Prints the suite summary
pub fn print_suite_summary(suite_name: &str, results: &[BenchCaseResult]) {
    println!(
        "\n========================================================================================================"
    );
    println!("  BENCHMARK SUITE SUMMARY: {}", suite_name);
    println!(
        "========================================================================================================"
    );
    println!(
        "{:<32} | {:<8} | {:<14} | {:<14} | {:<22} | {:<10}",
        "Case Name", "Match", "Nodes (Egg/Dl)", "Iter (Egg/Dl)", "Mean Time (Egg / Dull)", "Ratio"
    );
    println!("{:-<104}", "");

    for res in results {
        let match_icon = match (res.pure_match, res.dull_match) {
            (Some(true), Some(true)) => "✔ Both",
            (Some(true), Some(false)) => "[!] Pure",
            (Some(false), Some(true)) => "[!] Dull",
            (Some(false), Some(false)) => "X Fail",
            _ => "N/A",
        };

        let nodes_str = format!(
            "{}/{}",
            res.pure_stats.total_nodes, res.dull_stats.total_nodes
        );
        let iters_str = format!(
            "{}/{}",
            res.pure_stats.iterations, res.dull_stats.iterations
        );

        let (time_str, ratio_str) = match (&res.pure_est, &res.dull_est) {
            (Some(p), Some(d)) => {
                let r = d.mean.point_estimate / p.mean.point_estimate;
                (
                    format!(
                        "{}/{}",
                        format_ns(p.mean.point_estimate),
                        format_ns(d.mean.point_estimate)
                    ),
                    format!("{:.2}x", r),
                )
            }
            (Some(p), None) => (
                format!("{}/-", format_ns(p.mean.point_estimate)),
                "-".to_string(),
            ),
            (None, Some(d)) => (
                format!("-/{}", format_ns(d.mean.point_estimate)),
                "-".to_string(),
            ),
            (None, None) => ("-".to_string(), "-".to_string()),
        };

        println!(
            "{:<32} | {:<8} | {:<14} | {:<14} | {:<22} | {:<10}",
            res.name, match_icon, nodes_str, iters_str, time_str, ratio_str
        );
    }
    println!(
        "========================================================================================================\n"
    );
}

/// Prints the summary of all suites
pub fn print_global_report(suites: &[SuiteResult]) {
    println!(
        "\n========================================================================================================"
    );
    println!("  GLOBAL BENCHMARK SUMMARY (ALL SUITES)");
    println!(
        "========================================================================================================"
    );
    println!(
        "{:<20} | {:<8} | {:<10} | {:<16} | {:<16} | {:<10}",
        "Suite", "Cases", "Match Rate", "Nodes (Egg/Dull)", "Iter (Egg/Dull)", "Avg Ratio"
    );
    println!("{:-<104}", "");

    let mut total_cases = 0;
    let mut total_expected = 0;
    let mut total_matched = 0;
    let mut total_pure_nodes = 0;
    let mut total_dull_nodes = 0;
    let mut total_pure_iters = 0;
    let mut total_dull_iters = 0;
    let mut all_ratios = Vec::new();

    for suite in suites {
        total_cases += suite.cases.len();
        let mut s_p_nodes = 0;
        let mut s_d_nodes = 0;
        let mut s_p_iters = 0;
        let mut s_d_iters = 0;
        let mut s_exp = 0;
        let mut s_mat = 0;
        let mut s_ratios = Vec::new();

        for c in &suite.cases {
            s_p_nodes += c.pure_stats.total_nodes;
            s_d_nodes += c.dull_stats.total_nodes;
            s_p_iters += c.pure_stats.iterations;
            s_d_iters += c.dull_stats.iterations;
            if let (Some(true), Some(true)) = (c.pure_match, c.dull_match) {
                s_exp += 1;
                s_mat += 1;
            } else if c.pure_match.is_some() || c.dull_match.is_some() {
                s_exp += 1;
            }
            if let (Some(p), Some(d)) = (&c.pure_est, &c.dull_est) {
                let r = d.mean.point_estimate / p.mean.point_estimate;
                s_ratios.push(r);
                all_ratios.push(r);
            }
        }

        total_expected += s_exp;
        total_matched += s_mat;
        total_pure_nodes += s_p_nodes;
        total_dull_nodes += s_d_nodes;
        total_pure_iters += s_p_iters;
        total_dull_iters += s_d_iters;

        let match_str = if s_exp > 0 {
            format!("{}/{}", s_mat, s_exp)
        } else {
            "N/A".to_string()
        };

        let ratio_str = if !s_ratios.is_empty() {
            format!(
                "{:.2}x",
                s_ratios.iter().sum::<f64>() / s_ratios.len() as f64
            )
        } else {
            "-".to_string()
        };

        println!(
            "{:<20} | {:<8} | {:<10} | {:<16} | {:<16} | {:<10}",
            suite.name,
            suite.cases.len(),
            match_str,
            format!("{}/{}", s_p_nodes, s_d_nodes),
            format!("{}/{}", s_p_iters, s_d_iters),
            ratio_str
        );
    }

    println!("{:-<104}", "");
    let grand_match_str = if total_expected > 0 {
        format!("{}/{}", total_matched, total_expected)
    } else {
        "N/A".to_string()
    };
    let grand_ratio_str = if !all_ratios.is_empty() {
        format!(
            "{:.2}x",
            all_ratios.iter().sum::<f64>() / all_ratios.len() as f64
        )
    } else {
        "-".to_string()
    };

    println!(
        "{:<20} | {:<8} | {:<10} | {:<16} | {:<16} | {:<10}",
        "TOTAL / AVERAGE",
        total_cases,
        grand_match_str,
        format!("{}/{}", total_pure_nodes, total_dull_nodes),
        format!("{}/{}", total_pure_iters, total_dull_iters),
        grand_ratio_str
    );
    println!(
        "========================================================================================================\n"
    );
}
