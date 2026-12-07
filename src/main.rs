use chumsky::{Parser, prelude::*};
use clap::Parser as ClapParser;
use dull_lang::{
    engine::{DullInterpreter, cost_function::DynCostFunction, dull_rewrite},
    parser,
};
use egg::{EGraph, Extractor, RecExpr, Runner, SymbolLang};
use log::{Level, info, log_enabled};
use std::{
    path::{Path, PathBuf},
    str::FromStr,
};

/// Command line arguments
#[derive(ClapParser, Debug)]
#[command(version, about)]
struct Args {
    /// Input Dull file
    dull_path: PathBuf,

    /// Only parse the file; do not run the interpreter
    #[arg(long)]
    parse: bool,

    /// Input expression to be optimised
    #[arg(short, long)]
    input: String,

    /// Write the final e-graph as svg to this path
    #[arg(long)]
    svg: Option<PathBuf>,

    /// Write the e-graph of the input term as svg to this path
    #[arg(long)]
    svg_input: Option<PathBuf>,
}

fn main() {
    env_logger::init();
    let args = Args::parse();
    let (source_code, source_name) = load_dull_file(&args.dull_path);

    let result = parser::dull().parse(&source_code).into_result();
    match result {
        Ok(ast) => {
            info!("Successfully parsed! AST contains {} functions.", ast.len());
            for warning in parser::undefined_call_warnings(&ast) {
                eprintln!("warning: {warning}");
            }
            parser::print_ast::print(&ast);
            if args.parse {
                return;
            }

            let interpreter = DullInterpreter::new(ast.clone());
            let rw: egg::Rewrite<SymbolLang, ()> = dull_rewrite("dull-main", ast);

            let mut egraph = EGraph::<SymbolLang, ()>::default();
            let default = RecExpr::from_str("(Mul (Add 1 2) 1)").unwrap();
            let input_expr: RecExpr<SymbolLang> = args.input.parse().unwrap_or(default);
            let expr = egraph.add_expr(&input_expr);
            let runner = Runner::default().with_egraph(egraph.clone()).run(&[rw]);

            let mut final_egraph = runner.egraph.clone();
            let cost_function = interpreter.get_cost_function(&mut final_egraph);

            if let DynCostFunction::DullCostFn(ref cf) = cost_function {
                info!("Precomputed operator costs: {:?}", cf.costs);
            }

            let extractor = Extractor::new(&final_egraph, cost_function);
            let (cost, best_expr) = extractor.find_best(expr);
            println!("Input expression: {}", input_expr);
            println!("Best expression: {}", best_expr);

            for (graph, path) in [(&egraph, &args.svg_input), (&runner.egraph, &args.svg)] {
                if let Some(svg_path) = path {
                    if let Err(e) = graph.dot().to_svg(svg_path) {
                        eprintln!("Error writing svg {:?}: {}", svg_path, e);
                        std::process::exit(1);
                    }
                }
            }

            if log_enabled!(Level::Info) {
                egraph.dot().to_png("bild-vor.png").unwrap();
                runner.egraph.dot().to_png("bild-nach.png").unwrap();
                info!("Successfully generated egraph images.");
                info!("Best expression: {}", best_expr);
                info!("Cost of expression: {}", cost);
            }
        }
        Err(errors) => {
            parser::error_handler::handle_parse_errors(
                errors,
                &source_name.to_str().unwrap(),
                &source_code,
            );
            std::process::exit(1);
        }
    }
}

pub fn load_dull_file(file_path: &PathBuf) -> (String, PathBuf) {
    match std::fs::read_to_string(file_path) {
        Ok(content) => (content, file_path.clone()),
        Err(e) => {
            eprintln!("Error reading file {:?}: {}", file_path, e);
            std::process::exit(1);
        }
    }
}
