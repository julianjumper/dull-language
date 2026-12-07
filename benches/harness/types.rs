use dull_lang::ExecutionStats;
use egg::{CostFunction, Id, Language, Rewrite, SymbolLang};
use serde::Deserialize;
use std::time::Duration;

/// Penalises unexpanded tiling triggers
#[derive(Clone, Copy, Debug, Default)]
pub struct TilingCost;

impl CostFunction<SymbolLang> for TilingCost {
    type Cost = usize;
    fn cost<C>(&mut self, enode: &SymbolLang, mut costs: C) -> Self::Cost
    where
        C: FnMut(Id) -> Self::Cost,
    {
        let op = enode.op.as_str();
        let base = match op {
            "Tile1D" | "Tile2D" | "Tile2DSplit" | "Tile3D" | "TileGemm2D" | "TileGemm3D" | "TwoMM" | "Jacobi1D" | "Jacobi2D" => 1000,
            _ => 1,
        };
        enode.fold(base, |acc, id| acc + costs(id))
    }
}

/// Criterion estimate
#[derive(Deserialize, Clone, Debug)]
#[allow(dead_code)]
pub struct Estimate {
    pub point_estimate: f64,
}

#[derive(Deserialize, Clone, Debug)]
#[allow(dead_code)]
pub struct EstimatesJson {
    pub mean: Estimate,
    #[serde(default)]
    pub median: Option<Estimate>,
    #[serde(default)]
    pub std_dev: Option<Estimate>,
    #[serde(default)]
    pub slope: Option<Estimate>,
    #[serde(default)]
    pub median_abs_dev: Option<Estimate>,
}

pub fn format_ns(ns: f64) -> String {
    if ns >= 1_000_000.0 {
        format!("{:.2} ms", ns / 1_000_000.0)
    } else if ns >= 1_000.0 {
        format!("{:.2} µs", ns / 1_000.0)
    } else {
        format!("{:.2} ns", ns)
    }
}

/// Single benchmark case
#[derive(Clone)]
pub struct EGraphBenchCase<'a> {
    pub name: &'static str,
    pub input_expr_str: &'static str,
    pub expected_expr_str: Option<&'static str>,
    pub egg_rules: Option<Vec<Rewrite<SymbolLang, ()>>>,
    pub dull_source: Option<&'a str>,
}

impl<'a> EGraphBenchCase<'a> {
    #[allow(dead_code)]
    pub fn new(name: &'static str, input_expr_str: &'static str) -> Self {
        Self {
            name,
            input_expr_str,
            expected_expr_str: None,
            egg_rules: None,
            dull_source: None,
        }
    }

    pub fn with_expected(
        name: &'static str,
        input_expr_str: &'static str,
        expected_expr_str: &'static str,
    ) -> Self {
        Self {
            name,
            input_expr_str,
            expected_expr_str: Some(expected_expr_str),
            egg_rules: None,
            dull_source: None,
        }
    }

    #[allow(dead_code)]
    pub fn with_custom_rules(
        mut self,
        egg_rules: Vec<Rewrite<SymbolLang, ()>>,
        dull_source: &'a str,
    ) -> Self {
        self.egg_rules = Some(egg_rules);
        self.dull_source = Some(dull_source);
        self
    }

    #[allow(dead_code)]
    pub fn with_dull_source(mut self, dull_source: &'a str) -> Self {
        self.dull_source = Some(dull_source);
        self
    }
}

/// Limits for a benchmark run
#[derive(Clone, Copy, Debug)]
pub struct BenchSuiteLimits {
    pub time_limit: Duration,
    pub node_limit: usize,
    pub iter_limit: usize,
    /// SimpleScheduler instead of BackoffScheduler
    /// Backoff can ban the single Dull rewrite
    pub simple_scheduler: bool,
}

impl Default for BenchSuiteLimits {
    fn default() -> Self {
        Self {
            time_limit: Duration::from_secs(10),
            node_limit: 100_000,
            iter_limit: 30,
            simple_scheduler: false,
        }
    }
}

/// Criterion group settings
#[derive(Clone, Copy, Debug)]
pub struct BenchConfig {
    pub sample_size: usize,
    pub measurement_time: Duration,
    pub warm_up_time: Duration,
}

impl Default for BenchConfig {
    fn default() -> Self {
        Self {
            sample_size: 10,
            measurement_time: Duration::from_secs(1),
            warm_up_time: Duration::from_millis(500),
        }
    }
}

/// Extraction results and statistics of egg and Dull
#[derive(Clone, Debug)]
pub struct CaseEvaluation {
    pub pure_best: String,
    pub pure_cost: usize,
    pub pure_match: Option<bool>,
    pub pure_stats: ExecutionStats,

    pub strategy_best: Option<String>,
    pub strategy_cost: Option<usize>,
    pub strategy_match: Option<bool>,
    pub strategy_steps_applied: Option<usize>,

    pub dull_best: String,
    pub dull_cost: usize,
    pub dull_match: Option<bool>,
    pub dull_stats: ExecutionStats,
}

/// Relative paths of the generated visualisations
#[derive(Clone, Debug, Default)]
pub struct CaseVisuals {
    pub pure_svg_rel: Option<String>,
    pub dull_svg_rel: Option<String>,
    pub expected_svg_rel: Option<String>,
    pub violin_rel: Option<String>,
    pub pure_pdf_rel: Option<String>,
    pub pure_reg_rel: Option<String>,
    pub dull_pdf_rel: Option<String>,
    pub dull_reg_rel: Option<String>,
}

/// Results of one case
#[derive(Clone)]
pub struct BenchCaseResult {
    pub name: &'static str,
    pub input_expr_str: &'static str,
    pub expected_expr_str: Option<&'static str>,

    pub pure_best: String,
    pub pure_cost: usize,
    pub pure_match: Option<bool>,
    pub pure_stats: ExecutionStats,
    pub pure_est: Option<EstimatesJson>,

    pub strategy_best: Option<String>,
    pub strategy_cost: Option<usize>,
    pub strategy_match: Option<bool>,
    pub strategy_steps_applied: Option<usize>,
    pub strategy_est: Option<EstimatesJson>,

    pub dull_best: String,
    pub dull_cost: usize,
    pub dull_match: Option<bool>,
    pub dull_stats: ExecutionStats,
    pub dull_est: Option<EstimatesJson>,

    pub pure_svg_rel: Option<String>,
    pub dull_svg_rel: Option<String>,
    pub expected_svg_rel: Option<String>,
    pub violin_rel: Option<String>,
    pub pure_pdf_rel: Option<String>,
    pub pure_reg_rel: Option<String>,
    pub dull_pdf_rel: Option<String>,
    pub dull_reg_rel: Option<String>,
}

impl BenchCaseResult {
    pub fn new(
        name: &'static str,
        input_expr_str: &'static str,
        expected_expr_str: Option<&'static str>,
        eval: CaseEvaluation,
        pure_est: Option<EstimatesJson>,
        strategy_est: Option<EstimatesJson>,
        dull_est: Option<EstimatesJson>,
        visuals: CaseVisuals,
    ) -> Self {
        Self {
            name,
            input_expr_str,
            expected_expr_str,

            pure_best: eval.pure_best,
            pure_cost: eval.pure_cost,
            pure_match: eval.pure_match,
            pure_stats: eval.pure_stats,
            pure_est,

            strategy_best: eval.strategy_best,
            strategy_cost: eval.strategy_cost,
            strategy_match: eval.strategy_match,
            strategy_steps_applied: eval.strategy_steps_applied,
            strategy_est,

            dull_best: eval.dull_best,
            dull_cost: eval.dull_cost,
            dull_match: eval.dull_match,
            dull_stats: eval.dull_stats,
            dull_est,

            pure_svg_rel: visuals.pure_svg_rel,
            dull_svg_rel: visuals.dull_svg_rel,
            expected_svg_rel: visuals.expected_svg_rel,
            violin_rel: visuals.violin_rel,
            pure_pdf_rel: visuals.pure_pdf_rel,
            pure_reg_rel: visuals.pure_reg_rel,
            dull_pdf_rel: visuals.dull_pdf_rel,
            dull_reg_rel: visuals.dull_reg_rel,
        }
    }
}

/// Results of a whole suite
#[derive(Clone)]
pub struct SuiteResult<'a> {
    pub name: &'static str,
    #[allow(dead_code)]
    pub dull_source: &'a str,
    pub cases: Vec<BenchCaseResult>,
}
