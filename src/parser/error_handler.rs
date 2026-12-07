use std::path::PathBuf;

use ariadne::{Color, Label, Report, ReportKind, Source};
use chumsky::error::Rich;

pub fn handle_parse_errors(errors: Vec<Rich<'_, char>>, source_name: &str, source_code: &str) {
    for error in errors {
        let span = error.span();
        let report = Report::build(ReportKind::Error, (source_name, span.start..span.end))
            .with_message("Parsing error occurred")
            .with_label(
                Label::new((source_name, span.start..span.end))
                    .with_message(error.to_string())
                    .with_color(Color::Red),
            )
            .finish();

        report
            .print((source_name, Source::from(source_code)))
            .unwrap();
    }
}
