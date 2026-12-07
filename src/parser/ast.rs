#[derive(Clone, Debug, PartialEq)]
pub struct Function {
    pub name: String,
    pub args: Vec<String>,
    pub body: Expr,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Expr {
    Var(String),
    Num(f64),
    Inf,
    Call(String, Vec<Expr>),
    Macro(String, Vec<Expr>),
    Match(Box<Expr>, Vec<(Pattern, Expr)>),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Pattern {
    Wildcard,
    Var(String),
    Constructor(String, Vec<Pattern>),
    Num(f64),
}
