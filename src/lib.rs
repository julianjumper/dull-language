use egg::{Analysis, Language, Runner};

pub mod engine;
pub mod parser;

/// E-graph size and number of iterations
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ExecutionStats {
    pub total_nodes: usize,
    pub total_classes: usize,
    pub iterations: usize,
}

/// Reads the statistics of a finished runner
pub fn extract_stats<L: Language, N: Analysis<L>>(runner: &Runner<L, N>) -> ExecutionStats {
    ExecutionStats {
        total_nodes: runner.egraph.total_number_of_nodes(),
        total_classes: runner.egraph.number_of_classes(),
        iterations: runner.iterations.len(),
    }
}
