use crate::engine::node::DullNode;
use egg::{Analysis, EGraph, Id, Language};
use std::collections::HashMap;

/// Semi-term, either an existing e-class or a new node with children in Deref
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Semi<L> {
    Class(Id),
    L(L),
}

pub type ValueId = Id;
pub type Deref<L> = HashMap<ValueId, Semi<L>>;

/// Alias for Semi
pub type DullVal<L> = Semi<L>;

impl<L: Language + DullNode> Semi<L> {
    pub fn from_id(id: Id) -> Self {
        Semi::Class(id)
    }

    pub fn from_node(node: L) -> Self {
        Semi::L(node)
    }

    /// E-class id of a Class
    pub fn id(&self) -> Option<Id> {
        match self {
            Semi::Class(id) => Some(*id),
            Semi::L(_) => None,
        }
    }

    /// Node of an L
    pub fn node(&self) -> Option<&L> {
        match self {
            Semi::Class(_) => None,
            Semi::L(node) => Some(node),
        }
    }
}

/// Adds a value to the e-graph, only new nodes are inserted
pub fn add_semi<L: Language + DullNode, N: Analysis<L>>(
    vid: ValueId,
    deref: &Deref<L>,
    egraph: &mut EGraph<L, N>,
    memo: &mut HashMap<ValueId, Id>,
) -> Id {
    if let Some(&id) = memo.get(&vid) {
        return id;
    }
    let id = match &deref[&vid] {
        Semi::Class(c) => egraph.find(*c),
        Semi::L(l) => {
            let mut l = l.clone();
            for ch in l.children_mut() {
                *ch = add_semi(*ch, deref, egraph, memo);
            }
            egraph.add(l)
        }
    };
    memo.insert(vid, id);
    id
}

/// Existing e-class of a value if all its subterms are in the e-graph
pub fn resolve_eclass<L: Language + DullNode, N: Analysis<L>>(
    vid: ValueId,
    deref: &Deref<L>,
    egraph: &EGraph<L, N>,
) -> Option<Id> {
    match deref.get(&vid)? {
        Semi::Class(c) => Some(egraph.find(*c)),
        Semi::L(l) => {
            let mut l = l.clone();
            for ch in l.children_mut() {
                *ch = resolve_eclass(*ch, deref, egraph)?;
            }
            egraph.lookup(l).map(|id| egraph.find(id))
        }
    }
}

/// Equivalence by e-class or by structure
pub fn is_equiv<L: Language + DullNode, N: Analysis<L>>(
    v1: ValueId,
    v2: ValueId,
    deref: &Deref<L>,
    egraph: &EGraph<L, N>,
) -> bool {
    if v1 == v2 {
        return true;
    }
    match (resolve_eclass(v1, deref, egraph), resolve_eclass(v2, deref, egraph)) {
        (Some(c1), Some(c2)) => c1 == c2,
        _ => structurally_equiv(v1, v2, deref, egraph),
    }
}

fn structurally_equiv<L: Language + DullNode, N: Analysis<L>>(
    v1: ValueId,
    v2: ValueId,
    deref: &Deref<L>,
    egraph: &EGraph<L, N>,
) -> bool {
    if v1 == v2 {
        return true;
    }
    match (deref.get(&v1), deref.get(&v2)) {
        (Some(Semi::Class(c1)), Some(Semi::Class(c2))) => egraph.find(*c1) == egraph.find(*c2),
        (Some(Semi::L(l1)), Some(Semi::L(l2))) => {
            if l1.op() != l2.op() || l1.children().len() != l2.children().len() {
                return false;
            }
            l1.children()
                .iter()
                .zip(l2.children().iter())
                .all(|(&c1, &c2)| is_equiv(c1, c2, deref, egraph))
        }
        _ => false,
    }
}
