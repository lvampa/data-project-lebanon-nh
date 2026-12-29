//! A check that no export query skips the public rules.
//!
//! The rules (a flagged location publishes only its street, a type shows its plain name)
//! live in the views `public_locations` and `public_log_entries`. A query that read the
//! tables, or worked out a call category itself, would leave them out.

use std::fs;
use std::path::PathBuf;

const TABLES: [&str; 3] = ["log_entries", "locations", "location_spellings"];
const FUNCTION: &str = "call_category(";
/// The meetings tables keep document text and, later, applicants. Only the views publish.
const MEETING_TABLES: [&str; 6] = [
    "meetings",
    "meeting_documents",
    "meeting_boards",
    "meeting_text_checks",
    "meeting_summaries",
    "meeting_applications",
];
/// The property tables keep the owner of each sale, the full mailing address and more.
const PROPERTY_TABLES: [&str; 3] = ["properties", "property_sales", "tax_rates"];
const MEETING_VIEWS: [&str; 2] = ["public_meetings", "public_meeting_documents"];

fn sql_files() -> Vec<(String, String)> {
    sql_files_in("src/sql")
}

fn sql_files_in(folder: &str) -> Vec<(String, String)> {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(folder);
    let mut files: Vec<(String, String)> = fs::read_dir(&dir)
        .unwrap_or_else(|_| panic!("{folder} is readable"))
        .map(|entry| entry.expect("a directory entry").path())
        .filter(|path| path.extension().is_some_and(|ext| ext == "sql"))
        .map(|path| {
            let name = path.file_name().unwrap().to_string_lossy().into_owned();
            let text = fs::read_to_string(&path).expect("a readable query");
            (name, text)
        })
        .collect();
    files.sort();
    files
}

/// The query with its `--` comments removed, so a comment may name a table.
fn code_of(sql: &str) -> String {
    sql.lines()
        .map(|line| line.split("--").next().unwrap_or(""))
        .collect::<Vec<_>>()
        .join("\n")
}

fn is_identifier_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_'
}

/// Whether `word` appears as a whole name, so `public_log_entries` is not `log_entries`.
fn names(code: &str, word: &str) -> bool {
    code.match_indices(word).any(|(start, _)| {
        let before = code[..start].chars().next_back();
        let after = code[start + word.len()..].chars().next();
        !before.is_some_and(is_identifier_char) && !after.is_some_and(is_identifier_char)
    })
}

/// The Rust sources other than this one, whose strings may hold an inline query.
fn rust_sources() -> Vec<(String, String)> {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut files: Vec<(String, String)> = fs::read_dir(&dir)
        .expect("src is readable")
        .map(|entry| entry.expect("a directory entry").path())
        .filter(|path| path.extension().is_some_and(|ext| ext == "rs"))
        .filter(|path| {
            path.file_name()
                .is_some_and(|name| name != "public_rules.rs")
        })
        .map(|path| {
            let name = path.file_name().unwrap().to_string_lossy().into_owned();
            (name, fs::read_to_string(&path).expect("a readable source"))
        })
        .collect();
    files.sort();
    files
}

#[test]
fn there_are_queries_to_check() {
    assert!(sql_files().len() >= 3);
}

#[test]
fn no_query_reads_a_table_directly() {
    for (name, sql) in sql_files() {
        let code = code_of(&sql);
        for table in TABLES {
            assert!(
                !names(&code, table),
                "{name} reads {table}. Read the public view instead."
            );
        }
    }
}

/// Whether a Rust file mentions a table. "locations" is also a word and a folder, so for
/// that one only a query reading it counts.
fn mentions(source: &str, table: &str) -> bool {
    if table == "locations" {
        return ["FROM", "JOIN"]
            .iter()
            .any(|keyword| names(source, &format!("{keyword} {table}")));
    }
    names(source, table)
}

/// A query written inside a Rust file would skip the check above. This is a crude search of
/// the whole file, comments included.
#[test]
fn no_rust_source_names_a_table_for_an_inline_query() {
    for (name, source) in rust_sources() {
        for table in TABLES {
            assert!(
                !mentions(&source, table),
                "{name} names {table}. Put the query in src/sql and read the public view."
            );
        }
    }
}

#[test]
fn no_query_works_out_a_call_category_itself() {
    for (name, sql) in sql_files() {
        assert!(
            !code_of(&sql).contains(FUNCTION),
            "{name} calls call_category(). Read the view's category column instead."
        );
    }
}

/// The public site shows a type's plain name only, since the log's own text can describe a
/// person. The view does not expose it, and no query may ask for it by name.
#[test]
fn no_query_names_the_raw_incident_type() {
    for (name, sql) in sql_files() {
        assert!(
            !names(&code_of(&sql), "raw_incident_type"),
            "{name} names raw_incident_type. The public site gets the plain name only."
        );
    }
}

#[test]
fn no_query_works_out_the_traffic_flag_itself() {
    for (name, sql) in sql_files() {
        assert!(
            !code_of(&sql).contains("call_is_traffic("),
            "{name} calls call_is_traffic(). Read the view's is_traffic column instead."
        );
    }
}

#[test]
fn every_query_reads_a_public_view() {
    for (name, sql) in sql_files() {
        let code = code_of(&sql);
        assert!(
            names(&code, "public_log_entries") || names(&code, "public_locations"),
            "{name} reads no public view."
        );
    }
}

#[test]
fn the_check_tells_a_view_from_a_table() {
    assert!(names("FROM log_entries le", "log_entries"));
    assert!(names("JOIN location_spellings s", "location_spellings"));
    assert!(!names("FROM public_locations pl", "locations"));
    assert!(mentions("SELECT 1 FROM locations l", "locations"));
    assert!(!mentions(
        "the rules in shared/locations/osm.py",
        "locations"
    ));
    assert!(!names("FROM public_log_entries le", "log_entries"));
    assert!(!names("FROM log_entries_archive", "log_entries"));
}

#[test]
fn a_comment_may_name_a_table_but_code_may_not() {
    assert!(!names(
        &code_of("-- reads log_entries\nSELECT 1"),
        "log_entries"
    ));
    assert!(names(
        &code_of("SELECT 1 FROM log_entries -- ok"),
        "log_entries"
    ));
}

#[test]
fn no_meetings_query_reads_a_meetings_table() {
    let files = sql_files_in("src/meetings_sql");
    assert_ne!(files.len(), 0);
    for (name, sql) in files {
        let code = code_of(&sql);
        for table in MEETING_TABLES {
            assert!(
                !names(&code, table),
                "{name} reads {table}. Read a public meetings view instead."
            );
        }
        assert!(
            MEETING_VIEWS.iter().any(|view| names(&code, view)),
            "{name} reads no public meetings view."
        );
    }
}

/// "meetings" is also a module and a word, so only a query reading a table counts here.
#[test]
fn no_rust_source_reads_a_meetings_table_inline() {
    for (name, source) in rust_sources() {
        for table in MEETING_TABLES {
            for keyword in ["FROM", "JOIN"] {
                assert!(
                    !names(&source, &format!("{keyword} {table}")),
                    "{name} reads {table}. Put the query in src/meetings_sql and read a view."
                );
            }
        }
    }
}

#[test]
fn no_properties_query_reads_a_property_table() {
    let files = sql_files_in("src/properties_sql");
    assert_ne!(files.len(), 0);
    for (name, sql) in files {
        let code = code_of(&sql);
        for table in PROPERTY_TABLES {
            assert!(
                !names(&code, table),
                "{name} reads {table}. Read the public view instead."
            );
        }
        assert!(
            names(&code, "public_properties")
                || names(&code, "public_property_values")
                || names(&code, "public_property_sales")
                || names(&code, "public_tax_rates"),
            "{name} reads no public view."
        );
    }
}
