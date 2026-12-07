pub mod printer;
pub mod reporter;
pub mod suite;
pub mod types;
pub mod visualiser;

pub use reporter::generate_global_summary_report;
pub use suite::BenchSuite;
pub use types::{BenchSuiteLimits, EGraphBenchCase};

