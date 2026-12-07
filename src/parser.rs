use chumsky::{Boxed, error::Rich, prelude::*};
use std::collections::HashSet;

use crate::parser::ast::*;

pub mod ast;
pub mod error_handler;
pub mod print_ast;

pub type DullParser<'a, O> = Boxed<'a, 'a, &'a str, O, extra::Err<Rich<'a, char>>>;

pub fn parse(name: &'static str, source: &str) -> Vec<Function> {
    let functions = dull()
        .parse(source)
        .into_result()
        .unwrap_or_else(|e| panic!("Failed to parse Dull program '{}': {:?}", name, e));
    for warning in undefined_call_warnings(&functions) {
        log::warn!("{name}: {warning}");
    }
    functions
}

/// Warnings for calls of undefined lowercase names
/// The evaluator treats them as constructors, so they are most likely typos
pub fn undefined_call_warnings(functions: &[Function]) -> Vec<String> {
    fn visit(expr: &Expr, defined: &HashSet<&str>, out: &mut Vec<String>, function: &str) {
        match expr {
            Expr::Var(_) | Expr::Num(_) | Expr::Inf => {}
            Expr::Call(name, args) => {
                let lowercase = name.chars().next().is_some_and(|c| c.is_ascii_lowercase());
                if lowercase && !defined.contains(name.as_str()) {
                    let warning = format!(
                        "`{name}` in function `{function}` is not a defined function \
                         and is treated as a constructor"
                    );
                    if !out.contains(&warning) {
                        out.push(warning);
                    }
                }
                args.iter().for_each(|a| visit(a, defined, out, function));
            }
            Expr::Macro(_, args) => args.iter().for_each(|a| visit(a, defined, out, function)),
            Expr::Match(scrutinee, arms) => {
                visit(scrutinee, defined, out, function);
                arms.iter().for_each(|(_, rhs)| visit(rhs, defined, out, function));
            }
        }
    }

    let defined: HashSet<&str> = functions.iter().map(|f| f.name.as_str()).collect();
    let mut warnings = Vec::new();
    for function in functions {
        visit(&function.body, &defined, &mut warnings, &function.name);
    }
    warnings
}

/// Line comment starting with //
fn comment<'a>() -> DullParser<'a, ()> {
    just("//").then(none_of('\n').repeated()).ignored().boxed()
}

/// Whitespace and comments
fn ws<'a>() -> DullParser<'a, ()> {
    choice((
        any().filter(|c: &char| c.is_whitespace()).ignored(),
        comment(),
    ))
    .repeated()
    .ignored()
    .boxed()
}

fn ident<'a>() -> DullParser<'a, String> {
    text::ident().map(|s: &str| s.to_string()).boxed()
}

/// Identifier starting with an uppercase letter
fn constructor_name<'a>() -> DullParser<'a, String> {
    // try_map instead of filter for a better error message
    ident()
        .try_map(|s: String, span| {
            if s.chars().next().map_or(false, |c| c.is_ascii_uppercase()) {
                Ok(s)
            } else {
                Err(Rich::custom(
                    span,
                    "Expected constructor starting with uppercase letter",
                ))
            }
        })
        .boxed()
}

fn pattern<'a>() -> DullParser<'a, Pattern> {
    recursive(|pat| {
        let constructor_pattern = constructor_name()
            .then(
                pat.clone()
                    .separated_by(ws().ignore_then(just(',')).then_ignore(ws()))
                    .collect::<Vec<_>>()
                    .delimited_by(
                        ws().ignore_then(just('(').labelled("opening parenthesis"))
                            .then_ignore(ws()),
                        ws().ignore_then(just(')').labelled("closing parenthesis"))
                            .then_ignore(ws()),
                    )
                    // parentheses are optional for nullary constructors
                    .or_not(),
            )
            .map(|(name, args)| Pattern::Constructor(name, args.unwrap_or_default()));

        let wildcard = just('_').to(Pattern::Wildcard);

        let var_pattern = ident().try_map(|s: String, span| {
            // lone _ is the wildcard
            if s == "_" {
                Err(Rich::custom(span, "Unexpected wildcard"))
            } else if s
                .chars()
                .next()
                .map_or(false, |c| c.is_ascii_lowercase() || c == '_')
            {
                Ok(Pattern::Var(s))
            } else {
                Err(Rich::custom(
                    span,
                    "Expected variable name starting with lowercase letter",
                ))
            }
        });

        let num_pattern = number().map(Pattern::Num);

        // var before wildcard, so that _x is a variable
        choice((constructor_pattern, num_pattern, var_pattern, wildcard))
    })
    .boxed()
}

fn expr<'a>() -> DullParser<'a, Expr> {
    recursive(|expr| {
        let match_expr = text::keyword("match")
            .then_ignore(ws())
            .ignore_then(expr.clone())
            .then_ignore(
                ws().ignore_then(just('{').labelled("opening brace"))
                    .then_ignore(ws()),
            )
            .then(
                pattern()
                    .then_ignore(ws().ignore_then(just("=>")).then_ignore(ws()))
                    .then(expr.clone())
                    // trailing comma is optional
                    .separated_by(ws().ignore_then(just(',')).then_ignore(ws()))
                    .allow_trailing()
                    .collect::<Vec<_>>(),
            )
            .then_ignore(
                ws().ignore_then(just('}').labelled("closing brace"))
                    .then_ignore(ws()),
            )
            .map(|(scrutinee, branches)| Expr::Match(Box::new(scrutinee), branches));
        let macro_expr = ident()
            .then_ignore(just('!'))
            .then_ignore(ws())
            .then(
                expr.clone()
                    .separated_by(ws().ignore_then(just(',')).then_ignore(ws()))
                    .collect::<Vec<_>>()
                    .delimited_by(
                        ws().ignore_then(just('(').labelled("opening parenthesis"))
                            .then_ignore(ws()),
                        ws().ignore_then(just(')').labelled("closing parenthesis"))
                            .then_ignore(ws()),
                    ),
            )
            .map(|(name, args)| Expr::Macro(name, args));

        let num_expr = number().map(Expr::Num);
        let inf_expr = text::keyword("inf").to(Expr::Inf);
        // ident with arguments is a call, otherwise a variable
        let call_or_var = ident()
            .then(
                expr.clone()
                    .separated_by(ws().ignore_then(just(',')).then_ignore(ws()))
                    .collect::<Vec<_>>()
                    .delimited_by(
                        ws().ignore_then(just('(').labelled("opening parenthesis"))
                            .then_ignore(ws()),
                        ws().ignore_then(just(')').labelled("closing parenthesis"))
                            .then_ignore(ws()),
                    )
                    .or_not(),
            )
            .map(|(name, args)| {
                if let Some(args) = args {
                    Expr::Call(name, args)
                } else if name
                    .chars()
                    .next()
                    .map_or(false, |c| c.is_ascii_uppercase())
                {
                    Expr::Call(name, vec![])
                } else {
                    Expr::Var(name)
                }
            });

        choice((match_expr, macro_expr, num_expr, inf_expr, call_or_var))
    })
    .boxed()
}

/// Integer or decimal number, e.g. 42, -3, 0.5
fn number<'a>() -> DullParser<'a, f64> {
    just('-')
        .or_not()
        .then(text::digits(10))
        .then(just('.').then(text::digits(10)).or_not())
        .to_slice()
        .try_map(|s: &str, span| {
            s.parse::<f64>()
                .map_err(|e| Rich::custom(span, format!("Invalid number: {e}")))
        })
        .boxed()
}

fn func<'a>() -> DullParser<'a, Function> {
    text::keyword("fn")
        .ignore_then(ws())
        .ignore_then(ident())
        .then(
            ident()
                .separated_by(ws().ignore_then(just(',')).then_ignore(ws()))
                .collect::<Vec<_>>()
                .delimited_by(
                    ws().ignore_then(just('(').labelled("opening parenthesis"))
                        .then_ignore(ws()),
                    ws().ignore_then(just(')').labelled("closing parenthesis"))
                        .then_ignore(ws()),
                ),
        )
        .then_ignore(
            ws().ignore_then(just('{').labelled("opening brace"))
                .then_ignore(ws()),
        )
        .then(expr().clone())
        .then_ignore(
            ws().ignore_then(just('}').labelled("closing brace"))
                .then_ignore(ws()),
        )
        .map(|((name, args), body)| Function { name, args, body })
        .validate(|function, extra, emitter| {
            // main takes exactly one e-class
            if function.name == "main" && function.args.len() != 1 {
                emitter.emit(Rich::custom(
                    extra.span(),
                    format!(
                        "`main` must take exactly one parameter (the e-class), but takes {}",
                        function.args.len()
                    ),
                ));
            }
            function
        })
        .boxed()
}

pub fn dull<'a>() -> impl chumsky::Parser<'a, &'a str, Vec<Function>, extra::Err<Rich<'a, char>>> {
    ws().ignore_then(func().repeated().collect::<Vec<_>>())
        .then_ignore(ws())
        .boxed()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pat() {
        assert_eq!(pattern().parse("_").into_result(), Ok(Pattern::Wildcard));
        assert_eq!(
            pattern().parse("x").into_result(),
            Ok(Pattern::Var("x".to_string()))
        );
        assert_eq!(pattern().parse("42").into_result(), Ok(Pattern::Num(42.0)));
        assert_eq!(
            pattern().parse("-10").into_result(),
            Ok(Pattern::Num(-10.0))
        );
        assert_eq!(
            pattern().parse("Not(42)").into_result(),
            Ok(Pattern::Constructor(
                "Not".to_string(),
                vec![Pattern::Num(42.0)]
            ))
        );
    }

    #[test]
    fn test_expr() {
        assert_eq!(
            expr().parse("x").into_result(),
            Ok(Expr::Var("x".to_string()))
        );
        assert_eq!(
            expr().parse("foo(x, y)").into_result(),
            Ok(Expr::Call(
                "foo".to_string(),
                vec![Expr::Var("x".to_string()), Expr::Var("y".to_string())]
            ))
        );
        assert_eq!(
            expr().parse("extract_optimal!(e1)").into_result(),
            Ok(Expr::Macro(
                "extract_optimal".to_string(),
                vec![Expr::Var("e1".to_string())]
            ))
        );
        assert_eq!(
            expr().parse("my_macro!(x, 42)").into_result(),
            Ok(Expr::Macro(
                "my_macro".to_string(),
                vec![Expr::Var("x".to_string()), Expr::Num(42.0)]
            ))
        );
    }
}
