use std::collections::HashMap;

use egg::{AstSize, CostFunction, Id, Language};

use crate::engine::DullNode;

#[derive(Clone, Debug)]
pub enum DynCostFunction {
    AstSize,
    DullCostFn(DullCostFn),
}

impl<L: Language + DullNode> CostFunction<L> for DynCostFunction {
    type Cost = usize;
    fn cost<C>(&mut self, enode: &L, costs: C) -> Self::Cost
    where
        C: FnMut(Id) -> Self::Cost,
    {
        match self {
            DynCostFunction::AstSize => AstSize.cost(enode, costs),
            DynCostFunction::DullCostFn(cf) => cf.cost(enode, costs),
        }
    }
}

#[derive(Clone, Debug)]
pub struct DullCostFn {
    pub costs: HashMap<String, usize>,
    pub default_cost: usize,
}

impl<L: Language + DullNode> CostFunction<L> for DullCostFn {
    type Cost = usize;
    fn cost<C>(&mut self, enode: &L, mut costs: C) -> Self::Cost
    where
        C: FnMut(Id) -> Self::Cost,
    {
        let base_cost = self
            .costs
            .get(enode.op())
            .copied()
            .unwrap_or(self.default_cost);
        enode.fold(base_cost, |sum, id| sum.saturating_add(costs(id)))
    }
}
