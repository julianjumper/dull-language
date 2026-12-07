use super::*;
use std::fmt;

impl fmt::Display for Pattern {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Pattern::Wildcard => write!(f, "_"),
            Pattern::Num(n) => write!(f, "{}", n),
            Pattern::Var(name) => write!(f, "{}", name),
            Pattern::Constructor(name, args) => {
                if args.is_empty() {
                    write!(f, "{}", name)
                } else {
                    write!(f, "{}(", name)?;
                    for (i, arg) in args.iter().enumerate() {
                        if i > 0 {
                            write!(f, ", ")?;
                        }
                        write!(f, "{}", arg)?;
                    }
                    write!(f, ")")
                }
            }
        }
    }
}

impl fmt::Display for Expr {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Expr::Var(name) => write!(f, "{}", name),
            Expr::Num(number) => write!(f, "{}", number),
            Expr::Inf => write!(f, "inf"),
            Expr::Call(name, args) => {
                write!(f, "{}(", name)?;
                for (i, arg) in args.iter().enumerate() {
                    if i > 0 {
                        write!(f, ", ")?;
                    }
                    write!(f, "{}", arg)?;
                }
                write!(f, ")")
            }
            Expr::Macro(name, args) => {
                write!(f, "{}!(", name)?;
                for (i, arg) in args.iter().enumerate() {
                    if i > 0 {
                        write!(f, ", ")?;
                    }
                    write!(f, "{}", arg)?;
                }
                write!(f, ")")
            }
            Expr::Match(target, _) => {
                write!(f, "match {}", target)
            }
        }
    }
}

fn pretty_print_expr(expr: &Expr, prefix: &str, is_last: bool) {
    let connector = if is_last { "└── " } else { "├── " };
    match expr {
        Expr::Var(name) => {
            println!(
                "{}{}\u{001b}[34mVar({})\u{001b}[0m",
                prefix, connector, name
            );
        }
        Expr::Num(number) => {
            println!(
                "{}{}\u{001b}[33mNumber({})\u{001b}[0m",
                prefix, connector, number
            );
        }
        Expr::Inf => println!("{}{}\u{001b}[33mInf\u{001b}[0m", prefix, connector),
        Expr::Call(name, args) => {
            println!(
                "{}{}\u{001b}[32mCall {}(...)\u{001b}[0m",
                prefix, connector, name
            );
            let next_prefix = format!("{}{}", prefix, if is_last { "    " } else { "│   " });
            for (i, arg) in args.iter().enumerate() {
                pretty_print_expr(arg, &next_prefix, i == args.len() - 1);
            }
        }
        Expr::Macro(name, args) => {
            println!(
                "{}{}\u{001b}[1;33mMacro {}!(...)\u{001b}[0m",
                prefix, connector, name
            );
            let next_prefix = format!("{}{}", prefix, if is_last { "    " } else { "│   " });
            for (i, arg) in args.iter().enumerate() {
                pretty_print_expr(arg, &next_prefix, i == args.len() - 1);
            }
        }
        Expr::Match(target, branches) => {
            println!(
                "{}{}\u{001b}[35mmatch {}\u{001b}[0m",
                prefix, connector, target
            );
            let next_prefix = format!("{}{}", prefix, if is_last { "    " } else { "│   " });
            for (i, (pat, body)) in branches.iter().enumerate() {
                let is_branch_last = i == branches.len() - 1;
                let branch_connector = if is_branch_last {
                    "└── "
                } else {
                    "├── "
                };
                println!(
                    "{}{}\u{001b}[36m{} =>\u{001b}[0m",
                    next_prefix, branch_connector, pat
                );
                let branch_prefix = format!(
                    "{}{}",
                    next_prefix,
                    if is_branch_last { "    " } else { "│   " }
                );
                pretty_print_expr(body, &branch_prefix, true);
            }
        }
    }
}

pub fn print(funcs: &[Function]) {
    println!("Program");
    for (i, func) in funcs.iter().enumerate() {
        let is_last = i == funcs.len() - 1;
        let connector = if is_last { "└── " } else { "├── " };
        let args_str = func.args.join(", ");
        println!(
            "{}{}\u{001b}[1;35mfn\u{001b}[0m \u{001b}[1;36m{}\u{001b}[0m({})",
            "", connector, func.name, args_str
        );
        let prefix = if is_last { "    " } else { "│   " };
        pretty_print_expr(&func.body, prefix, true);
    }
}
