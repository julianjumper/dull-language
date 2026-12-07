pub mod applier;
pub mod cost_function;
pub mod node;
pub mod pattern;
pub mod searcher;
pub mod val;

pub use applier::{DullInterpreter, DullApplier, Pending};
pub use node::DullNode;
pub use searcher::DullSearcher;
pub use val::DullVal;

use crate::parser::{ast::Function, parse};
use egg::{Analysis, Language, Rewrite, SymbolLang};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, RwLock};
use std::time::Instant;

static HAS_DEADLINE: AtomicBool = AtomicBool::new(false);
static DEADLINE: RwLock<Option<Instant>> = RwLock::new(None);

// interpreter counters, read by the eval binary
pub static MAIN_EVALS: AtomicU64 = AtomicU64::new(0);
pub static FN_CALLS: AtomicU64 = AtomicU64::new(0);
pub static MEMO_HITS: AtomicU64 = AtomicU64::new(0);
pub static RESULTS: AtomicU64 = AtomicU64::new(0);

#[derive(Debug, Clone, Copy, Default)]
pub struct InterpreterCounters {
    pub main_evals: u64,
    pub fn_calls: u64,
    pub memo_hits: u64,
    pub results: u64,
}

pub fn reset_counters() {
    for counter in [&MAIN_EVALS, &FN_CALLS, &MEMO_HITS, &RESULTS] {
        counter.store(0, Ordering::Relaxed);
    }
}

pub fn read_counters() -> InterpreterCounters {
    InterpreterCounters {
        main_evals: MAIN_EVALS.load(Ordering::Relaxed),
        fn_calls: FN_CALLS.load(Ordering::Relaxed),
        memo_hits: MEMO_HITS.load(Ordering::Relaxed),
        results: RESULTS.load(Ordering::Relaxed),
    }
}

pub fn set_execution_deadline(deadline: Option<Instant>) {
    if let Some(d) = deadline {
        *DEADLINE.write().unwrap() = Some(d);
        HAS_DEADLINE.store(true, Ordering::Release);
    } else {
        HAS_DEADLINE.store(false, Ordering::Release);
        *DEADLINE.write().unwrap() = None;
    }
}

pub fn is_deadline_exceeded() -> bool {
    if !HAS_DEADLINE.load(Ordering::Relaxed) {
        return false;
    }
    if let Ok(guard) = DEADLINE.read() {
        if let Some(d) = *guard {
            return Instant::now() >= d;
        }
    }
    false
}

/// Egg rewrite built from a Dull searcher and applier
pub fn dull_rewrite<L, N>(name: &str, functions: Vec<Function>) -> Rewrite<L, N>
where
    L: Language + DullNode + Send + Sync + 'static,
    N: Analysis<L>,
{
    let interpreter = Arc::new(DullInterpreter::new(functions));
    let pending: Pending<L> = Arc::default();
    Rewrite::new(
        name,
        DullSearcher::new(interpreter, pending.clone()),
        DullApplier::new(pending),
    )
    .unwrap()
}

/// Parses a Dull program and creates an egg Rewrite
pub fn compile_dull_program(name: &'static str, source: &str) -> Rewrite<SymbolLang, ()> {
    let functions: Vec<Function> = parse(name, source);

    dull_rewrite(name, functions)
}
