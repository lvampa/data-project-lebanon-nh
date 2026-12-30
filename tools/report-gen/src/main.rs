#![deny(clippy::all, clippy::pedantic)]

mod activity;
mod ballots;
mod db;
mod elections;
#[cfg(test)]
mod export_contract_tests;
mod meetings;
mod officials;
mod output;
mod properties;
mod property_summary;
#[cfg(test)]
mod public_rules;
mod roads;
mod stats;

use anyhow::Result;
use chrono::{Duration, NaiveDate};
use clap::Parser;
use std::path::PathBuf;

#[derive(Parser)]
#[command(about = "Generate static JSON report files from PostgreSQL")]
struct Args {
    /// Output directory for JSON files
    #[arg(long, default_value = "data/export")]
    output_dir: PathBuf,

    /// First day of police log data to publish, as YYYY-MM-DD. By default the export covers
    /// the 365 days that end on the last log day, which is what the site's ranges count back
    /// from.
    #[arg(long)]
    since: Option<NaiveDate>,
}

/// The days the public site covers, ending on the last log day.
const WINDOW_DAYS: i64 = 365;

/// The first day of the window that ends on `last`.
fn window_start(last: NaiveDate) -> NaiveDate {
    last - Duration::days(WINDOW_DAYS - 1)
}

/// The pins and the first day they cover. Without a `--since`, the window ends on the last
/// day an entry on a pin falls on, so the card counts and the Places counts cover the same
/// 365 days. The last log day is the first guess; if the entries on a pin end earlier, the
/// query runs again from the window that ends there.
async fn fetch_window(
    pool: &sqlx::PgPool,
    since: Option<NaiveDate>,
) -> Result<(NaiveDate, Vec<db::PlaceRow>)> {
    if let Some(since) = since {
        return Ok((since, db::fetch_places(pool, since).await?));
    }
    let guess = db::fetch_last_log_day(pool)
        .await?
        .ok_or_else(|| anyhow::anyhow!("the log has no entries to export"))?;
    let places = db::fetch_places(pool, window_start(guess)).await?;
    match next_window(guess, activity::last_day(&places)?)? {
        Window::Keep => Ok((window_start(guess), places)),
        Window::Rerun(since) => {
            let places = db::fetch_places(pool, since).await?;
            anyhow::ensure!(
                activity::last_day(&places)?.is_some(),
                "no entries on a pin since {since}"
            );
            Ok((since, places))
        }
    }
}

enum Window {
    /// The guess was right, so the places already cover the window.
    Keep,
    /// The entries on a pin end earlier, so the places are fetched again from this day.
    Rerun(NaiveDate),
}

/// What to do after the first fetch, which started 364 days before `guess`, the last log day.
/// `on_a_pin` is the last day an entry on a pin falls on, or None when the window holds none.
fn next_window(guess: NaiveDate, on_a_pin: Option<NaiveDate>) -> Result<Window> {
    match on_a_pin {
        None => anyhow::bail!("no entries on a pin in the 365 days ending {guess}"),
        // An entry reported after the last log day is a typo, and cannot move the window.
        Some(last) if last >= guess => Ok(Window::Keep),
        Some(last) => Ok(Window::Rerun(window_start(last))),
    }
}

#[tokio::main]
async fn main() -> Result<()> {
    let args = Args::parse();
    dotenvy::dotenv().ok();

    let database_url =
        std::env::var("DATABASE_URL").map_err(|_| anyhow::anyhow!("DATABASE_URL not set"))?;

    let pool = sqlx::PgPool::connect(&database_url).await?;

    let (since, mut places) = fetch_window(&pool, args.since).await?;
    println!("  covering {since} on");

    let total = db::fetch_total(&pool, since).await?;

    let roads = roads::assign(&mut places);
    // The stats count the entries on a pin, so they come after the pins.
    let stats = stats::build(total, since, &places)?;
    println!(
        "✓ stats.json  ({} total incidents, {} on a pin)",
        stats.total, stats.mapped_total
    );
    output::write_json(&args.output_dir, "stats.json", &stats)?;
    let unfolded: i64 = places
        .iter()
        .filter(|place| place.address.kind == "place")
        .map(|place| place.address.traffic_count)
        .sum();
    if unfolded > 0 {
        println!("  {unfolded} place traffic entries have no street pin, and stay on the place");
    }
    let addresses: Vec<&db::Address> = places.iter().map(|place| &place.address).collect();
    println!("✓ addresses.json  ({} rows)", addresses.len());
    output::write_json(&args.output_dir, "addresses.json", &addresses)?;

    let places_dir = args.output_dir.join("places");
    output::reset_dir(&places_dir)?;
    for place in &places {
        let card: serde_json::Value = serde_json::from_str(&place.card)?;
        output::write_json(&places_dir, &format!("{}.json", place.address.id), &card)?;
    }
    println!("✓ places/  ({} files)", places.len());

    let activity = activity::build(&places, roads, since)?;
    println!(
        "✓ activity.json  ({} entries, {} of the {} in range are on the map)",
        activity.entries(),
        percent_on_map(activity.entries(), stats.total),
        stats.total
    );
    output::write_json_compact(&args.output_dir, "activity.json", &activity)?;

    let staff = db::fetch_staff(&pool).await?;
    println!("✓ staff.json  ({} rows)", staff.len());
    output::write_json(&args.output_dir, "staff.json", &staff)?;

    let properties = properties::fetch(&pool).await?;
    // Built first, so a figure that cannot be worked out stops the export before
    // properties/ is emptied.
    let property_summary = property_summary::build(&properties)?;
    let owners = property_summary::owner_list(&properties)?;
    let properties_dir = args.output_dir.join("properties");
    let written = properties::write(&properties_dir, &properties)?;
    println!(
        "✓ properties/  (index and {} parcel files, {} left out for no address or assessment)",
        written.parcels, written.skipped
    );
    println!(
        "✓ properties/summary.json  ({} tax rates, {} fairness sales, {} largest owners)",
        property_summary.tax_rates.len(),
        property_summary.fairness.sales,
        property_summary.owners.largest.len()
    );
    output::write_json(&properties_dir, "summary.json", &property_summary)?;
    println!("✓ properties/owners.json  ({} owners)", owners.len());
    output::write_json_compact(&properties_dir, "owners.json", &owners)?;
    output::write_json(&properties_dir, "zones.json", &properties::ZONES_STUB)?;
    // The old single file held owners' street mailing addresses, and `aws s3 sync --delete`
    // keeps a file that is still on this disk.
    if output::remove_file(&args.output_dir, "properties.json")? {
        println!("  removed the old properties.json");
    }
    // An export folder from an earlier run still has it, and check-export refuses it.
    if output::remove_file(&args.output_dir, "incidents.json")? {
        println!("  removed the old incidents.json");
    }

    let elections = elections::build(&pool).await?;
    println!(
        "✓ elections.json  ({} elections, {} with ward counts, {} places)",
        elections.elections.len(),
        elections
            .elections
            .iter()
            .filter(|e| e.wards.is_some())
            .count(),
        elections.population.places.len()
    );
    output::write_json(&args.output_dir, "elections.json", &elections)?;

    let meetings = meetings::build(&pool).await?;
    println!(
        "✓ meetings.json  ({} meetings, {} boards)",
        meetings.meetings.len(),
        meetings.boards.len()
    );
    output::write_json(&args.output_dir, "meetings.json", &meetings)?;

    Ok(())
}

/// The share of in-range entries that sit on a pin, in tenths of a percent: "92.3%".
fn percent_on_map(on_map: usize, total: i64) -> String {
    let total = u64::try_from(total).unwrap_or(0);
    if total == 0 {
        return "no entries".to_string();
    }
    let on_map = u64::try_from(on_map).unwrap_or(u64::MAX);
    let tenths = (on_map * 1000 + total / 2) / total;
    format!("{}.{}%", tenths / 10, tenths % 10)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_share_on_the_map_is_in_tenths_of_a_percent() {
        assert_eq!(percent_on_map(91, 100), "91.0%");
        assert_eq!(percent_on_map(923, 1000), "92.3%");
        assert_eq!(percent_on_map(2, 3), "66.7%");
        assert_eq!(percent_on_map(0, 10), "0.0%");
        assert_eq!(percent_on_map(10, 10), "100.0%");
    }

    #[test]
    fn the_share_on_the_map_with_no_entries_says_so() {
        assert_eq!(percent_on_map(0, 0), "no entries");
    }

    #[test]
    fn since_is_left_to_the_last_log_day_by_default() {
        let args = Args::try_parse_from(["report-gen"]).unwrap();
        assert_eq!(args.since, None);
    }

    #[test]
    fn the_window_is_kept_when_the_last_day_on_a_pin_is_the_last_log_day() {
        let day = NaiveDate::from_ymd_opt(2026, 11, 30).unwrap();
        assert!(matches!(next_window(day, Some(day)), Ok(Window::Keep)));
    }

    #[test]
    fn an_entry_reported_after_the_last_log_day_does_not_move_the_window() {
        let guess = NaiveDate::from_ymd_opt(2026, 11, 30).unwrap();
        let typo = NaiveDate::from_ymd_opt(2099, 1, 1).unwrap();
        assert!(matches!(next_window(guess, Some(typo)), Ok(Window::Keep)));
    }

    #[test]
    fn the_window_moves_back_when_the_entries_on_a_pin_end_earlier() {
        let guess = NaiveDate::from_ymd_opt(2026, 11, 30).unwrap();
        let last = NaiveDate::from_ymd_opt(2026, 11, 28).unwrap();
        match next_window(guess, Some(last)) {
            Ok(Window::Rerun(since)) => assert_eq!(since, window_start(last)),
            _ => panic!("expected a rerun"),
        }
    }

    #[test]
    fn a_window_with_no_entries_on_a_pin_is_an_error() {
        let guess = NaiveDate::from_ymd_opt(2026, 11, 30).unwrap();
        assert!(next_window(guess, None).is_err());
    }

    #[test]
    fn the_window_is_365_days_ending_on_the_last_log_day() {
        let last = NaiveDate::from_ymd_opt(2026, 11, 30).unwrap();
        let first = window_start(last);
        assert_eq!(first, NaiveDate::from_ymd_opt(2025, 12, 1).unwrap());
        assert_eq!((last - first).num_days() + 1, 365);
    }

    #[test]
    fn since_takes_an_iso_date() {
        let args = Args::try_parse_from(["report-gen", "--since", "2025-12-01"]).unwrap();
        assert_eq!(args.since, NaiveDate::from_ymd_opt(2025, 12, 1));
    }

    #[test]
    fn since_rejects_anything_else() {
        assert!(Args::try_parse_from(["report-gen", "--since", "last year"]).is_err());
    }
}
