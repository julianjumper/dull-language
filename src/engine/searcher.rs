use crate::engine::{
    applier::{CheapestNodes, DullInterpreter, MemoisedCalls, Pending},
    node::DullNode,
};
use egg::{Analysis, EGraph, Id, Language, SearchMatches, Searcher, Subst, Var};
use log::warn;
use std::sync::Arc;

/// Search phase of a Dull rewrite
/// Evaluates main on every e-class and hands the results to the applier
pub struct DullSearcher<L> {
    interpreter: Arc<DullInterpreter>,
    pending: Pending<L>,
}

impl<L> DullSearcher<L> {
    pub fn new(interpreter: Arc<DullInterpreter>, pending: Pending<L>) -> Self {
        Self {
            interpreter,
            pending,
        }
    }
}

impl<L: Language + DullNode, N: Analysis<L>> Searcher<L, N> for DullSearcher<L> {
    fn search_with_limit(&self, egraph: &EGraph<L, N>, limit: usize) -> Vec<SearchMatches<'_, L>> {
        if !egraph.clean {
            warn!("Dull search on an e-graph that is not rebuilt; matches may be missed");
        }
        // drop results of an earlier pass whose apply phase never ran
        let mut pending = self.pending.lock().unwrap();
        pending.clear();

        let cheapest_nodes = self
            .interpreter
            .uses_extract_optimal()
            .then(|| CheapestNodes::new(egraph, self.interpreter.get_cost_function(egraph)));

        let mut memoised_calls = MemoisedCalls::new();
        let mut matches = Vec::new();
        for class in egraph.classes() {
            if matches.len() >= limit || crate::engine::is_deadline_exceeded() {
                break;
            }
            let results = self.interpreter.eval_main(
                class.id,
                egraph,
                cheapest_nodes.as_ref(),
                &mut memoised_calls,
            );
            if results.is_empty() {
                continue;
            }
            crate::engine::RESULTS.fetch_add(results.len() as u64, std::sync::atomic::Ordering::Relaxed);
            pending.insert(class.id, results);
            matches.push(SearchMatches {
                eclass: class.id,
                substs: vec![Subst::default()],
                ast: None,
            });
        }
        matches
    }

    fn search_eclass_with_limit(
        &self,
        _egraph: &EGraph<L, N>,
        _eclass: Id,
        _limit: usize,
    ) -> Option<SearchMatches<'_, L>> {
        // all results of a pass must come from the same e-graph
        unimplemented!("DullSearcher only supports search_with_limit")
    }

    fn vars(&self) -> Vec<Var> {
        vec![]
    }
}
