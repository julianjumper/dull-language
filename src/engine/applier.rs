use crate::engine::{
    cost_function::{DullCostFn, DynCostFunction},
    node::DullNode,
    pattern::match_pattern_pat,
    val::{Deref, Semi, ValueId, add_semi, resolve_eclass},
};
use egg::{Analysis, Applier, EGraph, Extractor, Id, Language, PatternAst, Subst, Symbol};
use log::warn;
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex};

use crate::parser::ast::{Expr, Function, Pattern};

const CALL_STACK_LIMIT: usize = 200;

/// index of a hash-consed key node, equal terms get the same id.
pub type KeyId = usize;

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
enum KeyNode {
    Class(Id),
    Term(String, Vec<KeyId>),
}

pub type CallKey = (String, Vec<KeyId>);

/// Memoised function calls of one search pass
#[derive(Default)]
pub struct MemoisedCalls {
    nodes: Vec<KeyNode>,
    ids: HashMap<KeyNode, KeyId>,
    results: HashMap<CallKey, Vec<KeyId>>,
}

impl MemoisedCalls {
    pub fn new() -> Self {
        Self::default()
    }

    fn intern(&mut self, node: KeyNode) -> KeyId {
        if let Some(&id) = self.ids.get(&node) {
            return id;
        }
        let id = self.nodes.len();
        self.nodes.push(node.clone());
        self.ids.insert(node, id);
        id
    }

    /// Key of a value, seen avoids visiting shared subterms twice
    fn key<L: Language + DullNode, N: Analysis<L>>(
        &mut self,
        vid: ValueId,
        deref: &Deref<L>,
        egraph: &EGraph<L, N>,
        seen: &mut HashMap<ValueId, KeyId>,
    ) -> KeyId {
        if let Some(&id) = seen.get(&vid) {
            return id;
        }
        let node = match deref.get(&vid) {
            Some(Semi::Class(c)) => KeyNode::Class(egraph.find(*c)),
            Some(Semi::L(l)) => {
                let children = l
                    .children()
                    .iter()
                    .map(|&ch| self.key(ch, deref, egraph, seen))
                    .collect();
                KeyNode::Term(l.op().to_string(), children)
            }
            None => KeyNode::Class(vid),
        };
        let id = self.intern(node);
        seen.insert(vid, id);
        id
    }

    /// Writes a key back into deref, written avoids duplicate subterms
    fn write<L: Language + DullNode>(
        &self,
        key: KeyId,
        deref: &mut Deref<L>,
        written: &mut HashMap<KeyId, ValueId>,
    ) -> ValueId {
        if let Some(&value_id) = written.get(&key) {
            return value_id;
        }
        let value = match &self.nodes[key] {
            KeyNode::Class(eclass) => Semi::Class(*eclass),
            KeyNode::Term(operator, children) => {
                let children = children
                    .iter()
                    .map(|&child| self.write(child, deref, written))
                    .collect();
                Semi::L(L::make(operator, children))
            }
        };
        let value_id = ValueId::from(deref.len());
        deref.insert(value_id, value);
        written.insert(key, value_id);
        value_id
    }
}

pub struct EvaluationContext<'a, L> {
    /// Active calls, for cycle detection
    pub stack: HashSet<CallKey>,
    pub memoised_calls: MemoisedCalls,
    /// Only set if the program uses extract_optimal!
    pub cheapest_nodes: Option<&'a CheapestNodes<L>>,
}

impl<'a, L> EvaluationContext<'a, L> {
    pub fn new(
        cheapest_nodes: Option<&'a CheapestNodes<L>>,
        memoised_calls: MemoisedCalls,
    ) -> Self {
        Self {
            stack: HashSet::new(),
            memoised_calls,
            cheapest_nodes,
        }
    }
}

/// cheapest e-node of every e-class, built once per search pass so that extract_optimal!
/// does not run a new extractor on every call.
pub struct CheapestNodes<L> {
    nodes: HashMap<Id, L>,
}

impl<L: Language + DullNode> CheapestNodes<L> {
    pub fn new<N: Analysis<L>>(egraph: &EGraph<L, N>, cost_function: DynCostFunction) -> Self {
        let extractor = Extractor::new(egraph, cost_function);
        let nodes = egraph
            .classes()
            .map(|class| (class.id, extractor.find_best_node(class.id).clone()))
            .collect();
        Self { nodes }
    }

    /// writes the cheapest term of eclass into deref and returns its root.
    fn write_cheapest_term<N: Analysis<L>>(
        &self,
        eclass: Id,
        egraph: &EGraph<L, N>,
        deref: &mut Deref<L>,
        written_classes: &mut HashMap<Id, ValueId>,
    ) -> ValueId {
        let eclass = egraph.find(eclass);
        if let Some(&value_id) = written_classes.get(&eclass) {
            return value_id;
        }
        let mut node = self.nodes[&eclass].clone();
        for child in node.children_mut() {
            *child = self.write_cheapest_term(*child, egraph, deref, written_classes);
        }
        let value_id = ValueId::from(deref.len());
        deref.insert(value_id, Semi::L(node));
        written_classes.insert(eclass, value_id);
        value_id
    }
}

fn dedup_states<L: Language + DullNode, N: Analysis<L>>(
    states: Vec<(Deref<L>, ValueId)>,
    egraph: &EGraph<L, N>,
    memoised_calls: &mut MemoisedCalls,
) -> Vec<(Deref<L>, ValueId)> {
    if states.len() <= 1 {
        return states;
    }
    let mut seen = HashSet::new();
    let mut unique = Vec::with_capacity(states.len());
    for (d, vid) in states {
        let key = memoised_calls.key(vid, &d, egraph, &mut HashMap::new());
        if seen.insert(key) {
            unique.push((d, vid));
        }
    }
    unique
}

#[derive(Clone, Debug)]
pub struct DullInterpreter {
    functions: HashMap<String, Function>,
    uses_extract_optimal: bool,
}

fn mentions_extract_optimal(expression: &Expr) -> bool {
    match expression {
        Expr::Macro(name, args) => {
            name == "extract_optimal" || args.iter().any(mentions_extract_optimal)
        }
        Expr::Call(_, args) => args.iter().any(mentions_extract_optimal),
        Expr::Match(scrutinee, branches) => {
            mentions_extract_optimal(scrutinee)
                || branches
                    .iter()
                    .any(|(_, rhs)| mentions_extract_optimal(rhs))
        }
        Expr::Var(_) | Expr::Num(_) | Expr::Inf => false,
    }
}

impl DullInterpreter {
    /// Collect all functions in Dull program
    pub fn new(functions: Vec<Function>) -> Self {
        let mut map = HashMap::new();
        for f in functions {
            map.insert(f.name.clone(), f);
        }
        let uses_extract_optimal = map
            .values()
            .any(|function| mentions_extract_optimal(&function.body));
        Self {
            functions: map,
            uses_extract_optimal,
        }
    }

    /// whether any function calls extract_optimal!.
    pub fn uses_extract_optimal(&self) -> bool {
        self.uses_extract_optimal
    }

    /// Get function by name
    pub fn get_function(&self, name: &str) -> Option<&Function> {
        self.functions.get(name)
    }

    pub fn get_cost_function<L: Language + DullNode, N: Analysis<L>>(
        &self,
        egraph: &EGraph<L, N>,
    ) -> DynCostFunction {
        let Some(cost_fn) = self.get_function("cost") else {
            return DynCostFunction::AstSize;
        };
        let Some(arg_name) = cost_fn.args.first() else {
            return DynCostFunction::AstSize;
        };

        // get strings of all operators in egraph
        let operators: std::collections::HashSet<String> = egraph
            .classes()
            .flat_map(|class| class.nodes.iter().map(|n| n.op().to_string()))
            .collect();

        let mut op_costs = HashMap::new();

        // calculate cost of each operator
        for op in operators {
            let mut deref = Deref::new();
            let op_vid = ValueId::from(0);
            deref.insert(op_vid, Semi::L(L::make(&op, vec![])));

            let mut env = HashMap::new();
            env.insert(arg_name.clone(), op_vid);

            let result_states = self.eval_expr(&cost_fn.body, &env, deref, egraph);
            let cost = if let Some((res_deref, cost_vid)) = result_states.first() {
                match res_deref.get(cost_vid) {
                    Some(Semi::L(node)) => {
                        if node.op() == "inf" {
                            usize::MAX
                        } else {
                            node.op().parse::<usize>().unwrap_or(1)
                        }
                    }
                    Some(Semi::Class(c)) => {
                        let root_id = egraph.find(*c);
                        egraph[root_id]
                            .nodes
                            .iter()
                            .find_map(|node| {
                                if node.op() == "inf" {
                                    Some(usize::MAX)
                                } else {
                                    node.op().parse::<usize>().ok()
                                }
                            })
                            .unwrap_or(1)
                    }
                    None => 1,
                }
            } else {
                1
            };
            op_costs.insert(op, cost);
        }

        DynCostFunction::DullCostFn(DullCostFn {
            costs: op_costs,
            default_cost: 1,
        })
    }

    fn eval_inf<L: Language + DullNode>(&self, mut deref: Deref<L>) -> Vec<(Deref<L>, ValueId)> {
        let vid = ValueId::from(deref.len());
        deref.insert(vid, Semi::L(L::make("inf", vec![])));
        vec![(deref, vid)]
    }

    /// Evaluates an expression without memoisation
    pub fn eval_expr<L: Language + DullNode, N: Analysis<L>>(
        &self,
        expr: &Expr,
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
    ) -> Vec<(Deref<L>, ValueId)> {
        let mut context = EvaluationContext::new(None, MemoisedCalls::new());
        self.eval_expr_in_context(expr, env, deref, egraph, &mut context)
    }

    /// Evaluates main on an e-class without changing the e-graph
    /// memoised_calls is only valid for the same e-graph
    pub fn eval_main<L: Language + DullNode, N: Analysis<L>>(
        &self,
        eclass: Id,
        egraph: &EGraph<L, N>,
        cheapest_nodes: Option<&CheapestNodes<L>>,
        memoised_calls: &mut MemoisedCalls,
    ) -> Vec<(Deref<L>, ValueId)> {
        if crate::engine::is_deadline_exceeded() {
            return vec![];
        }
        crate::engine::MAIN_EVALS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let Some(main_fn) = self.get_function("main") else {
            return vec![];
        };
        let Some(param_name) = main_fn.args.first() else {
            return vec![];
        };

        let mut deref = Deref::new();
        let root_vid = ValueId::from(0);
        deref.insert(root_vid, Semi::Class(eclass));

        let mut env = HashMap::new();
        env.insert(param_name.clone(), root_vid);

        let mut context = EvaluationContext::new(cheapest_nodes, std::mem::take(memoised_calls));
        let root_key = context
            .memoised_calls
            .intern(KeyNode::Class(egraph.find(eclass)));
        context.stack.insert(("main".to_string(), vec![root_key]));
        let results = self.eval_expr_in_context(&main_fn.body, &env, deref, egraph, &mut context);
        *memoised_calls = context.memoised_calls;
        results
    }

    /// Evaluates an expression on the local store, the e-graph is read only
    pub fn eval_expr_in_context<L: Language + DullNode, N: Analysis<L>>(
        &self,
        expr: &Expr,
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        if crate::engine::is_deadline_exceeded() {
            return vec![];
        }
        match expr {
            Expr::Var(name) => self.eval_var(name, env, deref),
            Expr::Num(number) => self.eval_num(*number, deref),
            Expr::Inf => self.eval_inf(deref),
            Expr::Call(name, args) => self.eval_call(name, args, env, deref, egraph, context),
            Expr::Macro(name, args) => self.eval_macro(name, args, env, deref, egraph, context),
            Expr::Match(scrutinee, branches) => {
                self.eval_match(scrutinee, branches, env, deref, egraph, context)
            }
        }
    }

    fn eval_macro<L: Language + DullNode, N: Analysis<L>>(
        &self,
        name: &str,
        args: &[Expr],
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        match name {
            "extract_optimal" => {
                if let Some(target) = args.first() {
                    self.eval_extract_optimal(target, env, deref, egraph, context)
                } else {
                    warn!("extract_optimal! expects 1 argument");
                    vec![]
                }
            }
            unknown => {
                warn!("Unknown macro: {}!", unknown);
                vec![]
            }
        }
    }

    fn eval_extract_optimal<L: Language + DullNode, N: Analysis<L>>(
        &self,
        target: &Expr,
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        if crate::engine::is_deadline_exceeded() {
            return vec![];
        }
        let target_states = self.eval_expr_in_context(target, env, deref, egraph, context);
        if target_states.is_empty() {
            return vec![];
        }

        if let Some(cheapest_nodes) = context.cheapest_nodes {
            let mut results = Vec::with_capacity(target_states.len());
            for (mut deref, target_value_id) in target_states {
                if let Some(eclass) = resolve_eclass(target_value_id, &deref, egraph) {
                    let root = cheapest_nodes.write_cheapest_term(
                        eclass,
                        egraph,
                        &mut deref,
                        &mut HashMap::new(),
                    );
                    results.push((deref, root));
                } else {
                    // a virtual term that is not in the e-graph stays as it is
                    results.push((deref, target_value_id));
                }
            }
            return results;
        }

        let cost_fn = self.get_cost_function(egraph);
        let extractor = Extractor::new(egraph, cost_fn);

        let mut results = Vec::new();
        for (mut d, target_vid) in target_states {
            if let Some(c) = resolve_eclass(target_vid, &d, egraph) {
                let (_cost, best_expr) = extractor.find_best(c);
                let nodes = best_expr.as_ref();
                if nodes.is_empty() {
                    continue;
                }
                let mut vids = Vec::with_capacity(nodes.len());
                for node in nodes {
                    let mut mapped = node.clone();
                    for ch in mapped.children_mut() {
                        *ch = vids[usize::from(*ch)];
                    }
                    let vid = ValueId::from(d.len());
                    d.insert(vid, Semi::L(mapped));
                    vids.push(vid);
                }
                let root_vid = *vids.last().unwrap();
                results.push((d, root_vid));
            } else {
                // Already a concrete virtual term not in e-graph; return as-is
                results.push((d, target_vid));
            }
        }
        results
    }

    /// Evaluates a variable lookup or nullary constructor
    fn eval_var<L: Language + DullNode>(
        &self,
        name: &str,
        env: &HashMap<String, ValueId>,
        mut deref: Deref<L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        if let Some(&vid) = env.get(name) {
            vec![(deref, vid)]
        } else {
            let vid = ValueId::from(deref.len());
            deref.insert(vid, Semi::L(L::make(name, vec![])));
            vec![(deref, vid)]
        }
    }

    fn eval_num<L: Language + DullNode>(
        &self,
        number: f64,
        mut deref: Deref<L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        let vid = ValueId::from(deref.len());
        let num_str = number.to_string();
        deref.insert(vid, Semi::L(L::make(&num_str, vec![])));
        vec![(deref, vid)]
    }

    fn eval_args<L: Language + DullNode, N: Analysis<L>>(
        &self,
        args: &[Expr],
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, Vec<ValueId>)> {
        let mut states = vec![(deref, Vec::with_capacity(args.len()))];
        for arg in args {
            let mut next_states = Vec::new();
            for (d, cur_args) in states {
                if crate::engine::is_deadline_exceeded() {
                    return vec![];
                }
                let arg_outs = self.eval_expr_in_context(arg, env, d, egraph, context);
                for (sub_d, vid) in arg_outs {
                    let mut new_args = cur_args.clone();
                    new_args.push(vid);
                    next_states.push((sub_d, new_args));
                }
            }
            if next_states.is_empty() {
                return vec![];
            }
            states = next_states;
        }
        states
    }

    fn eval_call<L: Language + DullNode, N: Analysis<L>>(
        &self,
        name: &str,
        args: &[Expr],
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        if context.stack.len() > CALL_STACK_LIMIT {
            warn!("Reached call stack limit (>{CALL_STACK_LIMIT})");
            return vec![];
        }

        let states = self.eval_args(args, env, deref, egraph, context);
        if let Some(func) = self.get_function(name) {
            let mut results = Vec::new();
            for (d, arg_vids) in states {
                if crate::engine::is_deadline_exceeded() {
                    break;
                }
                let mut seen = HashMap::new();
                let arg_keys: Vec<KeyId> = arg_vids
                    .iter()
                    .map(|&v| context.memoised_calls.key(v, &d, egraph, &mut seen))
                    .collect();
                let call_key = (name.to_string(), arg_keys);
                if let Some(cached_results) = context.memoised_calls.results.get(&call_key) {
                    crate::engine::MEMO_HITS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    for &result_key in cached_results {
                        let mut cached_deref = d.clone();
                        let value_id = context.memoised_calls.write(
                            result_key,
                            &mut cached_deref,
                            &mut HashMap::new(),
                        );
                        results.push((cached_deref, value_id));
                    }
                    continue;
                }
                if context.stack.contains(&call_key) {
                    warn!("Detected a cycle in {} with args!", call_key.0);
                    continue;
                }

                context.stack.insert(call_key.clone());
                crate::engine::FN_CALLS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);

                let mut call_env = HashMap::new();
                for (param, &vid) in func.args.iter().zip(arg_vids.iter()) {
                    call_env.insert(param.clone(), vid);
                }

                let sub_results =
                    self.eval_expr_in_context(&func.body, &call_env, d, egraph, context);
                context.stack.remove(&call_key);

                // cache cut-off results too, otherwise cycles make the search exponential
                if !crate::engine::is_deadline_exceeded() {
                    let mut result_keys = Vec::with_capacity(sub_results.len());
                    for (sub_deref, value_id) in &sub_results {
                        let result_key = context.memoised_calls.key(
                            *value_id,
                            sub_deref,
                            egraph,
                            &mut HashMap::new(),
                        );
                        if !result_keys.contains(&result_key) {
                            result_keys.push(result_key);
                        }
                    }
                    context.memoised_calls.results.insert(call_key, result_keys);
                }
                results.extend(sub_results);
            }
            dedup_states(results, egraph, &mut context.memoised_calls)
        } else {
            // Constructor: allocate virtual node in deref without touching egraph
            let res = states
                .into_iter()
                .map(|(mut d, arg_vids)| {
                    let vid = ValueId::from(d.len());
                    let node = L::make(name, arg_vids);
                    d.insert(vid, Semi::L(node));
                    (d, vid)
                })
                .collect();
            dedup_states(res, egraph, &mut context.memoised_calls)
        }
    }

    fn eval_match<L: Language + DullNode, N: Analysis<L>>(
        &self,
        scrutinee: &Expr,
        branches: &[(Pattern, Expr)],
        env: &HashMap<String, ValueId>,
        deref: Deref<L>,
        egraph: &EGraph<L, N>,
        context: &mut EvaluationContext<'_, L>,
    ) -> Vec<(Deref<L>, ValueId)> {
        let scrutinee_states = self.eval_expr_in_context(scrutinee, env, deref, egraph, context);
        if scrutinee_states.is_empty() {
            return vec![];
        }

        let mut outs = Vec::new();
        for (d, vid) in scrutinee_states {
            let mut node_cases: Vec<Deref<L>> = Vec::new();
            if let Semi::Class(c) = &d[&vid] {
                for n in &egraph[*c].nodes {
                    let mut n = n.clone();
                    let mut d_case = d.clone();
                    for ch in n.children_mut() {
                        let v = ValueId::from(d_case.len());
                        d_case.insert(v, Semi::Class(*ch));
                        *ch = v;
                    }
                    d_case.insert(vid, Semi::L(n));
                    node_cases.push(d_case);
                }
            } else {
                node_cases.push(d);
            }

            for cur_d in node_cases {
                let mut matched_non_wildcard = false;
                for (pat, rhs) in branches {
                    if crate::engine::is_deadline_exceeded() {
                        break;
                    }
                    if matches!(pat, Pattern::Wildcard) {
                        if !matched_non_wildcard {
                            outs.extend(self.eval_expr_in_context(
                                rhs,
                                env,
                                cur_d.clone(),
                                egraph,
                                context,
                            ));
                        }
                        continue;
                    }

                    let pattern_matches =
                        match_pattern_pat(vid, pat, HashMap::new(), cur_d.clone(), egraph);
                    for (branch_d, opt_sigma) in pattern_matches {
                        if let Some(subsigma) = opt_sigma {
                            matched_non_wildcard = true;
                            let mut branch_env = env.clone();
                            branch_env.extend(subsigma);
                            outs.extend(self.eval_expr_in_context(
                                rhs,
                                &branch_env,
                                branch_d,
                                egraph,
                                context,
                            ));
                        }
                    }
                }
            }
        }
        dedup_states(outs, egraph, &mut context.memoised_calls)
    }
}

/// Results of main per matched e-class, passed from searcher to applier
pub type Pending<L> = Arc<Mutex<HashMap<Id, Vec<(Deref<L>, ValueId)>>>>;

/// Apply phase of a Dull rewrite
/// Adds the search results and unions them with the matched e-class
pub struct DullApplier<L> {
    pending: Pending<L>,
}

impl<L> DullApplier<L> {
    pub fn new(pending: Pending<L>) -> Self {
        Self { pending }
    }
}

impl<L: Language + DullNode, N: Analysis<L>> Applier<L, N> for DullApplier<L> {
    fn apply_one(
        &self,
        egraph: &mut EGraph<L, N>,
        eclass: Id,
        _subst: &Subst,
        _searcher_ast: Option<&PatternAst<L>>,
        _rule_name: Symbol,
    ) -> Vec<Id> {
        let Some(results) = self.pending.lock().unwrap().remove(&eclass) else {
            return vec![];
        };

        let mut changed = Vec::new();
        let mut unioned = HashSet::new();
        for (res_deref, result_vid) in results {
            let mut memo = HashMap::new();
            let result_id = add_semi(result_vid, &res_deref, egraph, &mut memo);

            let root_res = egraph.find(result_id);
            let root_curr = egraph.find(eclass);
            if root_curr != root_res && unioned.insert(root_res) && egraph.union(eclass, result_id)
            {
                changed.push(eclass);
            }
        }
        changed
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine::compile_dull_program;
    use egg::{Runner, SymbolLang};

    #[test]
    fn test_boolean_simplification() {
        let code = r#"
            fn main(expr) {
                match expr {
                    Not(Not(a)) => main(a),
                    Or(a, Not(a)) => True,
                    And(True, a) => main(a),
                    _ => expr,
                }
            }
        "#;
        let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("dull-main", code);
        let mut egraph = EGraph::<SymbolLang, ()>::default();
        let a = egraph.add(SymbolLang::leaf("a"));
        let not_a = egraph.add(SymbolLang::new("Not", vec![a]));
        let expr_or = egraph.add(SymbolLang::new("Or", vec![a, not_a]));

        let runner = Runner::default().with_egraph(egraph).run(&[rw]);
        let true_id = runner.egraph.lookup(SymbolLang::leaf("True")).unwrap();

        assert_eq!(runner.egraph.find(expr_or), runner.egraph.find(true_id));
    }

    #[test]
    fn test_extract_optimal_discards_suboptimal_structure() {
        let code = r#"
            fn main(x) {
                match x {
                    Wrapper(e) => check(extract_optimal!(e)),
                    _ => x,
                }
            }
            fn check(expr) {
                match expr {
                    Good(a) => Result(a),
                    Bad(a) => Failed(a),
                    _ => expr,
                }
            }
        "#;
        let rw: egg::Rewrite<SymbolLang, ()> = compile_dull_program("dull-main", code);
        let mut egraph = EGraph::<SymbolLang, ()>::default();

        let one = egraph.add(SymbolLang::leaf("1"));
        let two = egraph.add(SymbolLang::leaf("2"));
        let good_1 = egraph.add(SymbolLang::new("Good", vec![one]));
        let bad_1_inner = egraph.add(SymbolLang::new("Bad", vec![two]));
        let bad_1 = egraph.add(SymbolLang::new("Bad", vec![bad_1_inner]));

        egraph.union(good_1, bad_1);
        egraph.rebuild();

        let _wrapper = egraph.add(SymbolLang::new("Wrapper", vec![bad_1]));
        let runner = Runner::default().with_egraph(egraph).run(&[rw]);

        let result_1 = runner.egraph.lookup(SymbolLang::new("Result", vec![one]));
        assert!(result_1.is_some(), "Result(1) should be found");
        let failed_1 = runner.egraph.lookup(SymbolLang::new("Failed", vec![two]));
        assert!(failed_1.is_none(), "Failed should NOT be found");
    }
}
