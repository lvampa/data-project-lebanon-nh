//! `meetings.json`: every board's meetings, from the public meetings views, with a link to
//! each on Govinity. The page works out "the next 14 days" in the browser, since the export
//! is run by hand.

// Removed by whoever fills in the stubs: `expect` fails the build once nothing is dead.
#![expect(dead_code, reason = "scaffold: the stubs below do not read these yet")]

use anyhow::Result;
use chrono::{NaiveDate, NaiveDateTime, Utc};
use serde::Serialize;
use sqlx::PgPool;
use std::collections::BTreeMap;

use crate::officials::today_in_new_york;

#[derive(Debug, sqlx::FromRow)]
pub struct MeetingRow {
    pub id: i32,
    pub title: Option<String>,
    pub starts_at: Option<NaiveDateTime>,
    pub boards: Vec<String>,
    pub location: Option<String>,
    pub status: Option<String>,
    pub portal_url: String,
    pub has_recording: bool,
    pub has_transcript: bool,
}

#[derive(Debug, sqlx::FromRow)]
pub struct DocumentRow {
    pub meeting_id: i32,
    pub kind: String,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct BoardSummary {
    pub name: String,
    pub slug: String,
    pub held_by_year: BTreeMap<String, u32>,
    pub last_held: Option<NaiveDate>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct MeetingEntry {
    pub id: i32,
    pub title: Option<String>,
    pub starts_at: Option<NaiveDateTime>,
    pub boards: Vec<String>,
    pub location: Option<String>,
    pub status: Option<String>,
    pub url: String,
    /// Which of agenda, minutes, recording and transcript the meeting has, in that order.
    pub has: Vec<&'static str>,
}

#[derive(Debug, Serialize)]
pub struct MeetingsFile {
    pub generated_at: String,
    pub boards: Vec<BoardSummary>,
    pub meetings: Vec<MeetingEntry>,
}

pub async fn build(pool: &PgPool) -> Result<MeetingsFile> {
    let now = Utc::now();
    let meetings = sqlx::query_as::<_, MeetingRow>(include_str!("meetings_sql/meetings.sql"))
        .fetch_all(pool)
        .await?;
    let documents = sqlx::query_as::<_, DocumentRow>(include_str!("meetings_sql/documents.sql"))
        .fetch_all(pool)
        .await?;
    Ok(MeetingsFile {
        generated_at: now.to_rfc3339(),
        boards: boards_from(&meetings, today_in_new_york(now)),
        meetings: entries_from(&meetings, &documents),
    })
}

/// Held meetings per board per year, cancelled ones left out, and each board's last one.
pub fn boards_from(meetings: &[MeetingRow], today: NaiveDate) -> Vec<BoardSummary> {
    let _ = (meetings, today);
    unimplemented!("boards_from")
}

pub fn entries_from(meetings: &[MeetingRow], documents: &[DocumentRow]) -> Vec<MeetingEntry> {
    let _ = (meetings, documents);
    unimplemented!("entries_from")
}

/// The board page's address, such as `planning-board`.
pub fn slug_of(board: &str) -> String {
    let _ = board;
    unimplemented!("slug_of")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(day: &str) -> NaiveDateTime {
        NaiveDate::parse_from_str(day, "%Y-%m-%d")
            .unwrap()
            .and_hms_opt(18, 30, 0)
            .unwrap()
    }

    fn meeting(id: i32, day: &str, status: &str, boards: &[&str]) -> MeetingRow {
        MeetingRow {
            id,
            title: None,
            starts_at: Some(at(day)),
            boards: boards.iter().map(ToString::to_string).collect(),
            location: None,
            status: Some(status.to_string()),
            portal_url: format!("https://public.govinity.com/portal/lebanonnh/meetings/{id}"),
            has_recording: false,
            has_transcript: false,
        }
    }

    fn today() -> NaiveDate {
        NaiveDate::from_ymd_opt(2026, 12, 22).unwrap()
    }

    #[test]
    fn a_board_counts_held_meetings_by_year_and_leaves_out_cancelled_and_future_ones() {
        let meetings = [
            meeting(1, "2025-03-10", "Held", &["Planning Board"]),
            meeting(2, "2026-01-12", "Held", &["Planning Board"]),
            meeting(3, "2026-02-09", "Cancelled", &["Planning Board"]),
            meeting(4, "2026-12-28", "Scheduled", &["Planning Board"]),
        ];

        let boards = boards_from(&meetings, today());

        assert_eq!(boards.len(), 1);
        assert_eq!(boards[0].slug, "planning-board");
        assert_eq!(
            boards[0].held_by_year,
            BTreeMap::from([("2025".to_string(), 1), ("2026".to_string(), 1)])
        );
        assert_eq!(boards[0].last_held, NaiveDate::from_ymd_opt(2026, 1, 12));
    }

    #[test]
    fn a_joint_meeting_counts_for_each_of_its_boards() {
        let meetings = [meeting(
            1,
            "2026-01-12",
            "Held",
            &["Planning Board", "City Council"],
        )];

        let boards = boards_from(&meetings, today());

        assert_eq!(boards.len(), 2);
    }

    #[test]
    fn an_entry_links_to_the_portal_and_flags_its_agenda_and_minutes() {
        let meetings = [meeting(1, "2026-01-12", "Held", &["Planning Board"])];
        let documents = [DocumentRow {
            meeting_id: 1,
            kind: "minutes".to_string(),
        }];

        let entries = entries_from(&meetings, &documents);

        assert_eq!(entries[0].url, meetings[0].portal_url);
        assert_eq!(entries[0].boards, ["planning-board"]);
        assert_eq!(entries[0].has, ["minutes"]);
    }

    #[test]
    fn a_slug_is_lowercase_words_joined_by_hyphens() {
        assert_eq!(
            slug_of("Zoning Board of Adjustment"),
            "zoning-board-of-adjustment"
        );
    }
}
