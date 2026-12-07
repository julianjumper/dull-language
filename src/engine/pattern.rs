use crate::engine::node::DullNode;
use crate::engine::val::{is_equiv, resolve_eclass, Deref, Semi, ValueId};
use crate::parser::ast::Pattern;
use egg::{Analysis, EGraph, Language};
use std::collections::HashMap;

/// Variable bindings of a successful match
#[derive(Clone, Debug, PartialEq)]
pub struct PatternMatch<L> {
    pub bindings: HashMap<String, Semi<L>>,
}

impl<L> std::ops::Deref for PatternMatch<L> {
    type Target = HashMap<String, Semi<L>>;

    fn deref(&self) -> &Self::Target {
        &self.bindings
    }
}

impl<L> std::ops::DerefMut for PatternMatch<L> {
    fn deref_mut(&mut self) -> &mut Self::Target {
        &mut self.bindings
    }
}

/// Matches a pattern against a value, one branch per e-node choice
/// None marks a failed branch
pub fn match_pattern_pat<L: Language + DullNode, N: Analysis<L>>(
    vid: ValueId,
    pat: &Pattern,
    mut sigma: HashMap<String, ValueId>,
    deref: Deref<L>,
    egraph: &EGraph<L, N>,
) -> Vec<(Deref<L>, Option<HashMap<String, ValueId>>)> {
    match pat {
        Pattern::Wildcard => {
            vec![(deref, Some(sigma))]
        }
        Pattern::Var(v) => {
            if let Some(&old_vid) = sigma.get(v) {
                if is_equiv(old_vid, vid, &deref, egraph) {
                    vec![(deref, Some(sigma))]
                } else {
                    vec![(deref, None)]
                }
            } else {
                sigma.insert(v.clone(), vid);
                vec![(deref, Some(sigma))]
            }
        }
        Pattern::Num(n) => {
            if let Some(Semi::L(l)) = deref.get(&vid) {
                if l.children().is_empty() && l.op().parse::<f64>() == Ok(*n) {
                    vec![(deref, Some(sigma))]
                } else {
                    vec![(deref, None)]
                }
            } else if let Some(Semi::Class(c)) = deref.get(&vid) {
                let canonical_c = egraph.find(*c);
                let mut cases = Vec::new();
                for node in &egraph[canonical_c].nodes {
                    if node.children().is_empty() && node.op().parse::<f64>() == Ok(*n) {
                        let mut d = deref.clone();
                        d.insert(vid, Semi::L(node.clone()));
                        cases.push((d, Some(sigma.clone())));
                    } else {
                        let mut d = deref.clone();
                        d.insert(vid, Semi::L(node.clone()));
                        cases.push((d, None));
                    }
                }
                if cases.is_empty() {
                    vec![(deref, None)]
                } else {
                    cases
                }
            } else {
                vec![(deref, None)]
            }
        }
        Pattern::Constructor(constr, subpats) => {
            let mut cases: Vec<Deref<L>> = Vec::new();
            if let Some(Semi::Class(c)) = deref.get(&vid) {
                let canonical_c = egraph.find(*c);
                for n in &egraph[canonical_c].nodes {
                    let mut n = n.clone();
                    let mut d = deref.clone();
                    for ch in n.children_mut() {
                        let v = ValueId::from(d.len());
                        d.insert(v, Semi::Class(*ch));
                        *ch = v;
                    }
                    d.insert(vid, Semi::L(n));
                    cases.push(d);
                }
            } else {
                cases.push(deref);
            }

            let mut outs = Vec::new();
            for d in cases {
                let (op_matches, len_matches, l_children) = match &d[&vid] {
                    Semi::L(l) => (
                        l.op() == constr,
                        l.children().len() == subpats.len(),
                        l.children().to_vec(),
                    ),
                    _ => unreachable!(),
                };
                if !op_matches || !len_matches {
                    outs.push((d, None));
                    continue;
                }

                let mut nexts = vec![(d, sigma.clone())];
                for (p, &child_vid) in subpats.iter().zip(l_children.iter()) {
                    let mut cur_nexts = Vec::new();
                    for (cur_d, cur_sig) in nexts {
                        for (sub_d, opt_sig) in match_pattern_pat(child_vid, p, cur_sig, cur_d, egraph) {
                            if let Some(sig) = opt_sig {
                                cur_nexts.push((sub_d, sig));
                            } else {
                                outs.push((sub_d, None));
                            }
                        }
                    }
                    nexts = cur_nexts;
                    if nexts.is_empty() {
                        break;
                    }
                }
                outs.extend(nexts.into_iter().map(|(cur_d, cur_sig)| (cur_d, Some(cur_sig))));
            }
            outs
        }
    }
}

/// Matching helper for tests
pub fn match_pattern<L: Language + DullNode, N: Analysis<L>>(
    pattern: &Pattern,
    val: &Semi<L>,
    egraph: &EGraph<L, N>,
) -> Vec<PatternMatch<L>> {
    let mut deref = Deref::new();
    let vid = ValueId::from(0);
    deref.insert(vid, val.clone());
    let results = match_pattern_pat(vid, pattern, HashMap::new(), deref, egraph);
    let mut matches = Vec::new();
    for (d, opt_sig) in results {
        if let Some(sig) = opt_sig {
            let mut bindings = HashMap::new();
            for (k, v) in sig {
                let bound_val = match d.get(&v) {
                    Some(Semi::Class(c)) => Semi::Class(egraph.find(*c)),
                    Some(Semi::L(l)) => {
                        if let Some(c) = resolve_eclass(v, &d, egraph) {
                            Semi::Class(c)
                        } else {
                            Semi::L(l.clone())
                        }
                    }
                    None => Semi::Class(v),
                };
                bindings.insert(k, bound_val);
            }
            matches.push(PatternMatch { bindings });
        }
    }
    matches
}

#[cfg(test)]
mod tests {
    use super::*;
    use egg::{Id, SymbolLang};

    #[test]
    fn test_match_non_linear_pattern() {
        let mut egraph = EGraph::<SymbolLang, ()>::default();
        let a = egraph.add(SymbolLang::leaf("a"));
        let b = egraph.add(SymbolLang::leaf("b"));
        let pair_aa = egraph.add(SymbolLang::new("Pair", vec![a, a]));
        let pair_ab = egraph.add(SymbolLang::new("Pair", vec![a, b]));

        let pat = Pattern::Constructor(
            "Pair".to_string(),
            vec![Pattern::Var("x".to_string()), Pattern::Var("x".to_string())],
        );

        // pair(a, a) matches with x = a
        let matches_aa = match_pattern(&pat, &Semi::Class(pair_aa), &egraph);
        assert_eq!(matches_aa.len(), 1);
        assert_eq!(matches_aa[0].get("x"), Some(&Semi::Class(egraph.find(a))));

        // pair(a, b) does not match
        let matches_ab = match_pattern(&pat, &Semi::Class(pair_ab), &egraph);
        assert_eq!(matches_ab.len(), 0);
    }

    #[test]
    fn test_multi_match_in_same_eclass() {
        let mut egraph = EGraph::<SymbolLang, ()>::default();
        let one = egraph.add(SymbolLang::leaf("1"));
        let two = egraph.add(SymbolLang::leaf("2"));
        let foo1 = egraph.add(SymbolLang::new("Foo", vec![one]));
        let foo2 = egraph.add(SymbolLang::new("Foo", vec![two]));
        egraph.union(foo1, foo2);
        egraph.rebuild();

        let pat = Pattern::Constructor("Foo".to_string(), vec![Pattern::Var("v".to_string())]);
        let matches = match_pattern(&pat, &Semi::Class(foo1), &egraph);

        assert_eq!(matches.len(), 2);
        let bound_values: Vec<Id> = matches.iter().map(|m| m.get("v").unwrap().id().unwrap()).collect();
        assert!(bound_values.contains(&egraph.find(one)));
        assert!(bound_values.contains(&egraph.find(two)));
    }
}
