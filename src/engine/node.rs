use egg::{Id, Language, SymbolLang};

/// Language nodes the interpreter can inspect and build
pub trait DullNode: Language {
    /// Operator name
    fn op(&self) -> &str;
    /// Builds a node from operator and children
    fn make(op: &str, children: Vec<Id>) -> Self;
}

impl DullNode for SymbolLang {
    fn op(&self) -> &str {
        self.op.as_str()
    }

    fn make(op: &str, children: Vec<Id>) -> Self {
        SymbolLang::new(op, children)
    }
}
