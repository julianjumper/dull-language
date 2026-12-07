use std::path::PathBuf;
use std::{fs, io};

use super::printer::print_global_report;
use super::types::{BenchCaseResult, SuiteResult, format_ns};
use super::visualiser::project_root;

/// Markdown report of one case at report/cases/<case_name>.md
pub fn generate_case_report(suite_name: &str, res: &BenchCaseResult) {
    let cases_dir = project_root().join("report").join("cases");
    if let Err(e) = fs::create_dir_all(&cases_dir) {
        eprintln!("Warning: Failed to create report/cases directory: {}", e);
        return;
    }

    let mut md = String::new();

    md.push_str(&format!("# Benchmark Case Report: `{}`\n\n", res.name));
    md.push_str(&format!(
        "[← Back to Suite: `{}`](../{}.md) | [Global Benchmark Summary](../report.md)\n\n",
        suite_name, suite_name
    ));

    md.push_str("## 1. Overview\n\n");
    md.push_str(&format!(
        "- **Suite**: [`{}`](../{}.md)\n",
        suite_name, suite_name
    ));
    md.push_str(&format!("- **Benchmark Case**: `{}`\n", res.name));
    md.push_str(&format!(
        "- **Initial Expression**: `{}`\n",
        res.input_expr_str
    ));
    if let Some(exp_str) = res.expected_expr_str {
        md.push_str(&format!(
            "- **Expected Optimal Expression**: `{}`\n",
            exp_str
        ));
    }
    md.push('\n');

    md.push_str("## 2. Extracted Optimal Expressions & Verification\n\n");
    md.push_str("| Engine | Extracted Expression | Cost | Expected Match |\n");
    md.push_str("| :--- | :--- | :---: | :---: |\n");

    let pure_match_str = match res.pure_match {
        Some(true) => "✔ Matched",
        Some(false) => "X Mismatch",
        None => "N/A",
    };
    let dull_match_str = match res.dull_match {
        Some(true) => "✔ Matched",
        Some(false) => "X Mismatch",
        None => "N/A",
    };

    md.push_str(&format!(
        "| **Pure Egg** | `{}` | {} | {} |\n",
        res.pure_best, res.pure_cost, pure_match_str
    ));

    if let (Some(s_best), Some(s_cost)) = (&res.strategy_best, res.strategy_cost) {
        let s_match_str = match res.strategy_match {
            Some(true) => "✔ Matched",
            Some(false) => "X Mismatch",
            None => "N/A",
        };
        md.push_str(&format!(
            "| **Strategy (JVM)** | `{}` | {} | {} |\n",
            s_best, s_cost, s_match_str
        ));
    }

    md.push_str(&format!(
        "| **Dull** | `{}` | {} | {} |\n\n",
        res.dull_best, res.dull_cost, dull_match_str
    ));

    md.push_str("## 3. E-Graph Size & Iteration Statistics\n\n");
    md.push_str("| Engine | Total Nodes | Total Classes | Iterations |\n");
    md.push_str("| :--- | :---: | :---: | :---: |\n");
    md.push_str(&format!(
        "| **Pure Egg** | {} | {} | {} |\n",
        res.pure_stats.total_nodes, res.pure_stats.total_classes, res.pure_stats.iterations
    ));

    if let Some(steps) = res.strategy_steps_applied {
        md.push_str(&format!(
            "| **Strategy (JVM)** | {} (AST size) | - | {} steps |\n",
            res.strategy_cost.unwrap_or(0),
            steps
        ));
    }

    md.push_str(&format!(
        "| **Dull** | {} | {} | {} |\n\n",
        res.dull_stats.total_nodes, res.dull_stats.total_classes, res.dull_stats.iterations
    ));

    md.push_str("## 4. Criterion Runtime Performance\n\n");
    if let (Some(p), Some(d)) = (&res.pure_est, &res.dull_est) {
        md.push_str("| Engine | Mean Runtime | Median Runtime | Std Dev |\n");
        md.push_str("| :--- | :---: | :---: | :---: |\n");
        let fmt_opt = |opt: &Option<super::types::Estimate>| {
            opt.as_ref()
                .map(|e| format_ns(e.point_estimate))
                .unwrap_or_else(|| "-".to_string())
        };

        md.push_str(&format!(
            "| **Pure Egg** | {} | {} | {} |\n",
            format_ns(p.mean.point_estimate),
            fmt_opt(&p.median),
            fmt_opt(&p.std_dev)
        ));

        if let Some(ref s) = res.strategy_est {
            md.push_str(&format!(
                "| **Strategy (JVM)** | {} | {} | {} |\n",
                format_ns(s.mean.point_estimate),
                fmt_opt(&s.median),
                fmt_opt(&s.std_dev)
            ));
        }

        md.push_str(&format!(
            "| **Dull** | {} | {} | {} |\n\n",
            format_ns(d.mean.point_estimate),
            fmt_opt(&d.median),
            fmt_opt(&d.std_dev)
        ));
    } else {
        md.push_str("*Runtime estimates unavailable.*\n\n");
    }

    let has_crit =
        res.violin_rel.is_some() || res.pure_pdf_rel.is_some() || res.dull_pdf_rel.is_some();
    if has_crit {
        md.push_str("## 5. Criterion Performance Plots\n\n");
        if let Some(v) = &res.violin_rel {
            md.push_str("### Group Violin Plot Comparison\n");
            md.push_str(&format!("![Violin Plot](../{})\n\n", v));
        }
        if res.pure_pdf_rel.is_some()
            || res.dull_pdf_rel.is_some()
            || res.pure_reg_rel.is_some()
            || res.dull_reg_rel.is_some()
        {
            md.push_str("| Pure Egg (PDF / Regression) | Dull (PDF / Regression) |\n");
            md.push_str("| :---: | :---: |\n");
            md.push_str(&format!(
                "| ![]({}) ![]({}) | ![]({}) ![]({}) |\n\n",
                res.pure_pdf_rel
                    .as_ref()
                    .map(|s| format!("../{}", s))
                    .unwrap_or_default(),
                res.pure_reg_rel
                    .as_ref()
                    .map(|s| format!("../{}", s))
                    .unwrap_or_default(),
                res.dull_pdf_rel
                    .as_ref()
                    .map(|s| format!("../{}", s))
                    .unwrap_or_default(),
                res.dull_reg_rel
                    .as_ref()
                    .map(|s| format!("../{}", s))
                    .unwrap_or_default(),
            ));
        }
    }

    let has_egraphs =
        res.pure_svg_rel.is_some() || res.dull_svg_rel.is_some() || res.expected_svg_rel.is_some();
    if has_egraphs {
        md.push_str("## 6. Resulting E-Graphs Comparison\n\n");
        if let Some(exp) = &res.expected_svg_rel {
            md.push_str("### Expected Optimal E-Graph\n");
            md.push_str(&format!("![Expected Optimal E-Graph](../{})\n\n", exp));
        }
        if let Some(p) = &res.pure_svg_rel {
            md.push_str("### Pure Egg E-Graph\n");
            md.push_str(&format!("![Pure Egg E-Graph](../{})\n\n", p));
        }
        if let Some(d) = &res.dull_svg_rel {
            md.push_str("### Dull E-Graph\n");
            md.push_str(&format!("![Dull E-Graph](../{})\n\n", d));
        }
    }

    let case_report_file = cases_dir.join(format!("{}.md", res.name));
    if let Err(e) = fs::write(&case_report_file, &md) {
        eprintln!(
            "Warning: Failed to write individual case report to {}: {}",
            case_report_file.display(),
            e
        );
    }
}

/// Markdown report of a suite at report/<suite_name>.md
pub fn generate_suite_report(suite_name: &str, dull_source: &str, results: &[BenchCaseResult]) {
    let root_dir = project_root().join("report");
    if let Err(e) = fs::create_dir_all(&root_dir) {
        eprintln!("Warning: Failed to create report directory: {}", e);
        return;
    }

    let mut md = String::new();

    md.push_str(&format!("# Benchmark Suite Report: `{}`\n\n", suite_name));
    md.push_str("[← Back to Global Benchmark Summary](report.md)\n\n");

    md.push_str("## 1. Suite Overview\n\n");
    md.push_str(&format!("- **Suite Name**: `{}`\n", suite_name));
    md.push_str(&format!("- **Total Benchmark Cases**: {}\n", results.len()));
    md.push_str("\n<details>\n<summary><strong>View Dull Rewrite Rules</strong></summary>\n\n");
    md.push_str("```dull\n");
    md.push_str(dull_source.trim());
    md.push_str("\n```\n</details>\n\n");

    md.push_str("## 2. Summary Comparison\n\n");
    md.push_str("| Benchmark Case | Optimal Match | Pure Egg Cost | Dull Cost | Nodes (Egg / Dull) | Iterations (Egg / Dull) | Mean Time (Egg / Dull) | Ratio (Dull / Egg) | Case Report |\n");
    md.push_str("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n");

    let mut total_pure_nodes = 0;
    let mut total_dull_nodes = 0;
    let mut total_pure_iters = 0;
    let mut total_dull_iters = 0;
    let mut total_expected = 0;
    let mut total_matched = 0;
    let mut ratios: Vec<f64> = Vec::new();

    for res in results {
        total_pure_nodes += res.pure_stats.total_nodes;
        total_dull_nodes += res.dull_stats.total_nodes;
        total_pure_iters += res.pure_stats.iterations;
        total_dull_iters += res.dull_stats.iterations;

        let match_str = match (res.pure_match, res.dull_match) {
            (Some(true), Some(true)) => {
                total_expected += 1;
                total_matched += 1;
                "✔ Both"
            }
            (Some(true), Some(false)) => {
                total_expected += 1;
                "[!] Pure only"
            }
            (Some(false), Some(true)) => {
                total_expected += 1;
                "[!] Dull only"
            }
            (Some(false), Some(false)) => {
                total_expected += 1;
                "X Mismatch"
            }
            (None, None) => {
                if res.pure_cost == res.dull_cost {
                    "✔ Cost-eq"
                } else {
                    "Distinct"
                }
            }
            _ => "N/A",
        };

        let iter_diff_pct = if res.pure_stats.iterations > 0 {
            let diff = (res.dull_stats.iterations as f64 - res.pure_stats.iterations as f64)
                / (res.pure_stats.iterations as f64)
                * 100.0;
            format!("{:+0.0}%", diff)
        } else {
            "0%".to_string()
        };

        let (time_str, ratio_str) = match (&res.pure_est, &res.dull_est) {
            (Some(p), Some(d)) => {
                let r = d.mean.point_estimate / p.mean.point_estimate;
                ratios.push(r);
                (
                    format!(
                        "{} / {}",
                        format_ns(p.mean.point_estimate),
                        format_ns(d.mean.point_estimate)
                    ),
                    format!("{:.2}x", r),
                )
            }
            _ => ("-".to_string(), "-".to_string()),
        };

        let case_anchor = &res.name;
        md.push_str(&format!(
            "| [{}](\u{0023}{}) | {} | {} | {} | {} / {} | {} / {} ({}) | {} | {} | [Report →](cases/{}.md) |\n",
            res.name,
            case_anchor,
            match_str,
            res.pure_cost,
            res.dull_cost,
            res.pure_stats.total_nodes,
            res.dull_stats.total_nodes,
            res.pure_stats.iterations,
            res.dull_stats.iterations,
            iter_diff_pct,
            time_str,
            ratio_str,
            res.name,
        ));
    }

    let total_iter_diff_pct = if total_pure_iters > 0 {
        (total_dull_iters as f64 - total_pure_iters as f64) / (total_pure_iters as f64) * 100.0
    } else {
        0.0
    };

    let match_summary = if total_expected > 0 {
        format!(
            "{}/{} ({:.0}%)",
            total_matched,
            total_expected,
            (total_matched as f64 / total_expected as f64) * 100.0
        )
    } else {
        "N/A".to_string()
    };

    let avg_ratio_str = if !ratios.is_empty() {
        let avg: f64 = ratios.iter().sum::<f64>() / ratios.len() as f64;
        format!("{:.2}x avg", avg)
    } else {
        "-".to_string()
    };

    md.push_str(&format!(
        "| **Total / Avg** | **{}** | - | - | **{} / {}** | **{} / {} ({:+.1}%)** | - | **{}** | - |\n\n",
        match_summary,
        total_pure_nodes,
        total_dull_nodes,
        total_pure_iters,
        total_dull_iters,
        total_iter_diff_pct,
        avg_ratio_str,
    ));

    md.push_str("## 3. Key Observations\n\n");
    if total_expected > 0 {
        md.push_str(&format!(
            "- **Correctness**: {}/{} cases matched the expected optimal expression.\n",
            total_matched, total_expected
        ));
    }
    md.push_str(&format!(
        "- **Iterations**: Dull performed {} total iterations vs {} in Pure Egg ({:+.1}% difference across the suite).\n",
        total_dull_iters, total_pure_iters, total_iter_diff_pct
    ));
    md.push_str(&format!(
        "- **E-Graph Size**: Pure Egg generated {} total nodes across all cases, while Dull produced {} total nodes.\n",
        total_pure_nodes, total_dull_nodes
    ));
    if !ratios.is_empty() {
        let avg: f64 = ratios.iter().sum::<f64>() / ratios.len() as f64;
        md.push_str(&format!(
            "- **Runtime Ratio**: Mean runtime ratio across cases is {:.2}x (Dull / Pure Egg).\n",
            avg
        ));
    }
    md.push('\n');

    md.push_str("## 4. Case Breakdown\n\n");

    for res in results {
        md.push_str(&format!("### `{}`\n\n", res.name));
        md.push_str(&format!(
            "- **Initial Expression**: `{}`\n",
            res.input_expr_str
        ));
        if let Some(exp_str) = res.expected_expr_str {
            md.push_str(&format!(
                "- **Expected Optimal Expression**: `{}`\n",
                exp_str
            ));
        }
        md.push_str(&format!(
            "- **Full Case Report**: [cases/{}.md](cases/{}.md)\n",
            res.name, res.name
        ));
        md.push_str("\n**Extracted Optimal Expressions**:\n");

        let pure_match_tag = match res.pure_match {
            Some(true) => " (✔ Matched expected)",
            Some(false) => " (X Mismatch with expected)",
            None => "",
        };
        let dull_match_tag = match res.dull_match {
            Some(true) => " (✔ Matched expected)",
            Some(false) => " (X Mismatch with expected)",
            None => "",
        };

        md.push_str(&format!(
            "- **Pure Egg**: `{}` (Cost: {}){}\n",
            res.pure_best, res.pure_cost, pure_match_tag
        ));

        if let (Some(s_best), Some(s_cost)) = (&res.strategy_best, res.strategy_cost) {
            let s_tag = match res.strategy_match {
                Some(true) => " (✔ Matched expected)",
                Some(false) => " (X Mismatch with expected)",
                None => "",
            };
            md.push_str(&format!(
                "- **Strategy (JVM)**: `{}` (Cost: {}){}\n",
                s_best, s_cost, s_tag
            ));
        }

        md.push_str(&format!(
            "- **Dull**: `{}` (Cost: {}){}\n\n",
            res.dull_best, res.dull_cost, dull_match_tag
        ));

        md.push_str("#### Metrics\n\n");
        md.push_str("| Metric | Pure Egg | Strategy (JVM) | Dull |\n");
        md.push_str("| :--- | :---: | :---: | :---: |\n");

        let s_cost_str = res
            .strategy_cost
            .map(|c| format!("{} (AST)", c))
            .unwrap_or_else(|| "-".to_string());
        let s_steps_str = res
            .strategy_steps_applied
            .map(|st| format!("{} steps", st))
            .unwrap_or_else(|| "-".to_string());

        md.push_str(&format!(
            "| **Total Nodes** | {} | {} | {} |\n",
            res.pure_stats.total_nodes, s_cost_str, res.dull_stats.total_nodes,
        ));
        md.push_str(&format!(
            "| **Total Classes** | {} | - | {} |\n",
            res.pure_stats.total_classes, res.dull_stats.total_classes,
        ));
        md.push_str(&format!(
            "| **Iterations / Steps** | {} | {} | {} |\n",
            res.pure_stats.iterations, s_steps_str, res.dull_stats.iterations,
        ));

        if let (Some(p), Some(d)) = (&res.pure_est, &res.dull_est) {
            let s_time = res
                .strategy_est
                .as_ref()
                .map(|s| format_ns(s.mean.point_estimate))
                .unwrap_or_else(|| "-".to_string());

            md.push_str(&format!(
                "| **Mean Runtime** | {} | {} | {} |\n",
                format_ns(p.mean.point_estimate),
                s_time,
                format_ns(d.mean.point_estimate),
            ));
        }
        md.push('\n');

        let has_egraphs = res.pure_svg_rel.is_some() || res.dull_svg_rel.is_some();
        let has_crit =
            res.violin_rel.is_some() || res.pure_pdf_rel.is_some() || res.dull_pdf_rel.is_some();

        if has_egraphs || has_crit {
            md.push_str("<details>\n<summary><strong>Visualisations (E-Graphs & Performance Plots)</strong></summary>\n\n");

            if has_egraphs {
                md.push_str("#### E-Graphs\n\n");
                if res.expected_svg_rel.is_some() {
                    md.push_str("| Pure Egg | Dull | Expected |\n");
                    md.push_str("| :---: | :---: | :---: |\n");
                    md.push_str(&format!(
                        "| ![]({}) | ![]({}) | ![]({}) |\n\n",
                        res.pure_svg_rel.as_deref().unwrap_or(""),
                        res.dull_svg_rel.as_deref().unwrap_or(""),
                        res.expected_svg_rel.as_deref().unwrap_or("")
                    ));
                } else {
                    md.push_str("| Pure Egg | Dull |\n");
                    md.push_str("| :---: | :---: |\n");
                    md.push_str(&format!(
                        "| ![]({}) | ![]({}) |\n\n",
                        res.pure_svg_rel.as_deref().unwrap_or(""),
                        res.dull_svg_rel.as_deref().unwrap_or("")
                    ));
                }
            }

            if has_crit {
                md.push_str("#### Criterion Performance Plots\n\n");
                if let Some(v) = &res.violin_rel {
                    md.push_str(&format!("![Violin Plot]({})\n\n", v));
                }
                if res.pure_pdf_rel.is_some()
                    || res.dull_pdf_rel.is_some()
                    || res.pure_reg_rel.is_some()
                    || res.dull_reg_rel.is_some()
                {
                    md.push_str("| Pure Egg (PDF / Regression) | Dull (PDF / Regression) |\n");
                    md.push_str("| :---: | :---: |\n");
                    md.push_str(&format!(
                        "| ![]({}) ![]({}) | ![]({}) ![]({}) |\n\n",
                        res.pure_pdf_rel.as_deref().unwrap_or(""),
                        res.pure_reg_rel.as_deref().unwrap_or(""),
                        res.dull_pdf_rel.as_deref().unwrap_or(""),
                        res.dull_reg_rel.as_deref().unwrap_or("")
                    ));
                }
            }

            md.push_str("</details>\n\n");
        }
    }

    let suite_report_file = root_dir.join(format!("{}.md", suite_name));
    if let Err(e) = fs::write(&suite_report_file, &md) {
        eprintln!(
            "Warning: Failed to write benchmark suite report to {}: {}",
            suite_report_file.display(),
            e
        );
    } else {
        println!(
            "[+] Benchmark suite report successfully generated at {}",
            suite_report_file.display()
        );
    }
}

/// Summary of all suites at report/report.md
pub fn generate_global_summary_report(suites: &[SuiteResult]) {
    let root_dir = project_root().join("report");
    if let Err(e) = fs::create_dir_all(&root_dir) {
        eprintln!("Warning: Failed to create report directory: {}", e);
        return;
    }

    let mut md = String::new();

    md.push_str("# Global Benchmark Summary Report\n\n");
    md.push_str("Comprehensive performance and correctness summary across all benchmark suites comparing Dull with Pure Egg.\n\n");

    md.push_str("## 1. Cross-Suite Executive Summary\n\n");
    md.push_str("| Benchmark Suite | Cases | Optimal Match Rate | Total Nodes (Egg / Dull) | Total Iterations (Egg / Dull) | Iteration Change | Avg Mean Ratio (Dull / Egg) | Full Suite Report |\n");
    md.push_str("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n");

    let mut grand_total_cases = 0;
    let mut grand_total_expected = 0;
    let mut grand_total_matched = 0;
    let mut grand_pure_nodes = 0;
    let mut grand_dull_nodes = 0;
    let mut grand_pure_iters = 0;
    let mut grand_dull_iters = 0;
    let mut grand_ratios: Vec<f64> = Vec::new();

    for suite in suites {
        grand_total_cases += suite.cases.len();

        let mut suite_pure_nodes = 0;
        let mut suite_dull_nodes = 0;
        let mut suite_pure_iters = 0;
        let mut suite_dull_iters = 0;
        let mut suite_expected = 0;
        let mut suite_matched = 0;
        let mut suite_ratios: Vec<f64> = Vec::new();

        for res in &suite.cases {
            suite_pure_nodes += res.pure_stats.total_nodes;
            suite_dull_nodes += res.dull_stats.total_nodes;
            suite_pure_iters += res.pure_stats.iterations;
            suite_dull_iters += res.dull_stats.iterations;

            match (res.pure_match, res.dull_match) {
                (Some(true), Some(true)) => {
                    suite_expected += 1;
                    suite_matched += 1;
                }
                (Some(_), Some(_)) => {
                    suite_expected += 1;
                }
                _ => {}
            }

            if let (Some(p), Some(d)) = (&res.pure_est, &res.dull_est) {
                let r = d.mean.point_estimate / p.mean.point_estimate;
                suite_ratios.push(r);
                grand_ratios.push(r);
            }
        }

        grand_total_expected += suite_expected;
        grand_total_matched += suite_matched;
        grand_pure_nodes += suite_pure_nodes;
        grand_dull_nodes += suite_dull_nodes;
        grand_pure_iters += suite_pure_iters;
        grand_dull_iters += suite_dull_iters;

        let suite_match_summary = if suite_expected > 0 {
            format!(
                "{}/{} ({:.0}%)",
                suite_matched,
                suite_expected,
                (suite_matched as f64 / suite_expected as f64) * 100.0
            )
        } else {
            "N/A".to_string()
        };

        let suite_iter_change = if suite_pure_iters > 0 {
            format!(
                "{:+.1}%",
                (suite_dull_iters as f64 - suite_pure_iters as f64) / (suite_pure_iters as f64)
                    * 100.0
            )
        } else {
            "0%".to_string()
        };

        let suite_avg_ratio = if !suite_ratios.is_empty() {
            let avg: f64 = suite_ratios.iter().sum::<f64>() / suite_ratios.len() as f64;
            format!("{:.2}x", avg)
        } else {
            "-".to_string()
        };

        md.push_str(&format!(
            "| [{}]({}.md) | {} | {} | {} / {} | {} / {} | {} | {} | [View Report →]({}.md) |\n",
            suite.name,
            suite.name,
            suite.cases.len(),
            suite_match_summary,
            suite_pure_nodes,
            suite_dull_nodes,
            suite_pure_iters,
            suite_dull_iters,
            suite_iter_change,
            suite_avg_ratio,
            suite.name,
        ));
    }

    let grand_match_summary = if grand_total_expected > 0 {
        format!(
            "{}/{} ({:.0}%)",
            grand_total_matched,
            grand_total_expected,
            (grand_total_matched as f64 / grand_total_expected as f64) * 100.0
        )
    } else {
        "N/A".to_string()
    };

    let grand_iter_change = if grand_pure_iters > 0 {
        format!(
            "{:+.1}%",
            (grand_dull_iters as f64 - grand_pure_iters as f64) / (grand_pure_iters as f64) * 100.0
        )
    } else {
        "0%".to_string()
    };

    let grand_avg_ratio = if !grand_ratios.is_empty() {
        let avg: f64 = grand_ratios.iter().sum::<f64>() / grand_ratios.len() as f64;
        format!("{:.2}x", avg)
    } else {
        "-".to_string()
    };

    md.push_str(&format!(
        "| **Grand Total / Average** | **{}** | **{}** | **{} / {}** | **{} / {}** | **{}** | **{}** | - |\n\n",
        grand_total_cases,
        grand_match_summary,
        grand_pure_nodes,
        grand_dull_nodes,
        grand_pure_iters,
        grand_dull_iters,
        grand_iter_change,
        grand_avg_ratio,
    ));

    md.push_str("## 2. Key Global Takeaways\n\n");
    if grand_total_expected > 0 {
        md.push_str(&format!(
            "- **Correctness**: Across all suites, {} of {} benchmark cases produced optimal expressions matching expectations.\n",
            grand_total_matched, grand_total_expected
        ));
    }
    md.push_str(&format!(
        "- **Iteration Efficiency**: Dull performed {} total iterations vs {} in Pure Egg (overall {} difference).\n",
        grand_dull_iters, grand_pure_iters, grand_iter_change
    ));
    md.push_str(&format!(
        "- **E-Graph Size**: Pure Egg generated {} total nodes across all suites vs {} nodes in Dull.\n",
        grand_pure_nodes, grand_dull_nodes
    ));
    if !grand_ratios.is_empty() {
        md.push_str(&format!(
            "- **Runtime Performance**: Average mean runtime ratio across all benchmark cases is {}.\n",
            grand_avg_ratio
        ));
    }
    md.push('\n');

    md.push_str("## 3. Benchmark Suite Directory & Case Index\n\n");
    for suite in suites {
        md.push_str(&format!(
            "### Suite: [{}]({}.md)\n\n",
            suite.name, suite.name
        ));
        md.push_str("| Case Name | Optimal Match | Pure Egg Cost | Dull Cost | Nodes (Egg / Dull) | Iterations (Egg / Dull) | Individual Report |\n");
        md.push_str("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |\n");

        for res in &suite.cases {
            let match_str = match (res.pure_match, res.dull_match) {
                (Some(true), Some(true)) => "✔ Both",
                (Some(true), Some(false)) => "[!] Pure only",
                (Some(false), Some(true)) => "[!] Dull only",
                (Some(false), Some(false)) => "X Mismatch",
                _ => "N/A",
            };

            md.push_str(&format!(
                "| [{0}](cases/{0}.md) | {1} | {2} | {3} | {4} / {5} | {6} / {7} | [Case Report →](cases/{0}.md) |\n",
                res.name,
                match_str,
                res.pure_cost,
                res.dull_cost,
                res.pure_stats.total_nodes,
                res.dull_stats.total_nodes,
                res.pure_stats.iterations,
                res.dull_stats.iterations,
            ));
        }
        md.push('\n');
    }

    let report_file = root_dir.join("report.md");
    if let Err(e) = fs::write(&report_file, &md) {
        eprintln!(
            "Warning: Failed to write global report to {}: {}",
            report_file.display(),
            e
        );
    } else {
        println!(
            "[+] Global benchmark report successfully generated at {}",
            report_file.display()
        );
    }

    convert_report_to_html(root_dir, suites);
    print_global_report(suites);
}

/// Converts the markdown report to html
fn convert_report_to_html(report_dir: PathBuf, suites: &[SuiteResult<'_>]) {
    let mut summary =
        String::from("# Summary\n\n- [Global Benchmark Summary](report.md)\n\n---\n\n");
    for suite in suites {
        summary.push_str(&format!("- [{}]({}.md)\n", suite.name, suite.name));
        for case in &suite.cases {
            summary.push_str(&format!("  - [{0}](cases/{0}.md)\n", case.name));
        }
    }

    if let Err(e) = fs::write(report_dir.join("SUMMARY.md"), &summary) {
        eprintln!(
            "Warning: Failed to generate summary.md for HTML report to {}/SUMMARY.md: {}",
            report_dir.display(),
            e
        );
    } else {
        println!(
            "[+] SUMMARY.md for report successfully generated at {}/SUMMARY.md",
            report_dir.display()
        );
    }

    let book_toml = r#"[book]
title = "Global Benchmark Report"
src = "."

[build]
build-dir = "html"
"#;
    if let Err(e) = fs::write(report_dir.join("book.toml"), book_toml) {
        eprintln!(
            "Warning: Failed to write book.toml for mdbook to {}/book.toml: {}",
            report_dir.display(),
            e
        );
    }

    let mdbook = std::process::Command::new("mdbook")
        .arg("build")
        .current_dir(&report_dir)
        .status();

    match mdbook {
        Ok(status) if status.success() => {
            println!(
                "[+] Successfully converted markdown report to HTML at {}/html",
                report_dir.display()
            );
        }
        Ok(status) => {
            eprintln!(
                "Warning: mdbook build failed with status {} at {}",
                status,
                report_dir.display()
            );
        }
        Err(e) => {
            eprintln!(
                "Warning: Failed to execute mdbook at {}: {}",
                report_dir.display(),
                e
            );
        }
    }
}

pub fn copy_current_reports() {
    let report_dir = project_root().join("report");
    let copy_destination = report_dir.join("old_report");
    copy_directory(report_dir, copy_destination, "old_report").unwrap();
}

fn copy_directory(src: PathBuf, dst: PathBuf, except: &str) -> io::Result<()> {
    fs::create_dir_all(&dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let entry_type = entry.file_type()?;
        if entry.file_name() == except {
            continue;
        }
        if entry_type.is_dir() {
            copy_directory(entry.path(), dst.join(entry.file_name()), except)?;
        } else {
            fs::copy(entry.path(), dst.join(entry.file_name()))?;
        }
    }
    Ok(())
}
