//! `meetings.json`: every board's meetings, from the public meetings views, with a link to
//! each on Govinity. The page works out "the next 14 days" in the browser, since the export
//! is run by hand.

use anyhow::Result;
use chrono::{Datelike, NaiveDate, NaiveDateTime, Utc};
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
    /// Document types the listing names, which are known before the detail is fetched.
    pub listing_document_kinds: Vec<String>,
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
    let mut by_board: BTreeMap<&str, BoardSummary> = BTreeMap::new();
    for meeting in meetings {
        for name in &meeting.boards {
            by_board
                .entry(name)
                .or_insert_with(|| BoardSummary {
                    name: name.clone(),
                    slug: slug_of(name),
                    held_by_year: BTreeMap::new(),
                    last_held: None,
                })
                .count_if_held(meeting, today);
        }
    }
    by_board.into_values().collect()
}

impl BoardSummary {
    fn count_if_held(&mut self, meeting: &MeetingRow, today: NaiveDate) {
        let Some(day) = held_day(meeting, today) else {
            return;
        };
        *self.held_by_year.entry(day.year().to_string()).or_default() += 1;
        self.last_held = self.last_held.max(Some(day));
    }
}

/// The day of a meeting that has been held: dated before today and not cancelled.
fn held_day(meeting: &MeetingRow, today: NaiveDate) -> Option<NaiveDate> {
    let cancelled = meeting
        .status
        .as_deref()
        .is_some_and(|status| status.eq_ignore_ascii_case("cancelled"));
    let day = meeting.starts_at?.date();
    (!cancelled && day < today).then_some(day)
}

pub fn entries_from(meetings: &[MeetingRow], documents: &[DocumentRow]) -> Vec<MeetingEntry> {
    let mut kinds: BTreeMap<i32, Vec<&str>> = BTreeMap::new();
    for meeting in meetings {
        kinds
            .entry(meeting.id)
            .or_default()
            .extend(meeting.listing_document_kinds.iter().map(String::as_str));
    }
    for document in documents {
        kinds
            .entry(document.meeting_id)
            .or_default()
            .push(&document.kind);
    }
    meetings
        .iter()
        .map(|meeting| {
            let own_kinds = kinds.get(&meeting.id).map_or(&[][..], Vec::as_slice);
            MeetingEntry {
                id: meeting.id,
                title: meeting.title.clone(),
                starts_at: meeting.starts_at,
                boards: meeting.boards.iter().map(|name| slug_of(name)).collect(),
                location: meeting.location.clone(),
                status: meeting.status.clone(),
                url: meeting.portal_url.clone(),
                has: what_it_has(meeting, own_kinds),
            }
        })
        .collect()
}

/// Which of agenda, minutes, recording and transcript a meeting has, in that order.
fn what_it_has(meeting: &MeetingRow, kinds: &[&str]) -> Vec<&'static str> {
    let has_kind = |wanted: &[&str]| kinds.iter().any(|kind| wanted.contains(kind));
    [
        ("agenda", has_kind(&["agenda_outline", "agenda_package"])),
        ("minutes", has_kind(&["minutes"])),
        ("recording", meeting.has_recording),
        (
            "transcript",
            meeting.has_transcript || has_kind(&["transcript"]),
        ),
    ]
    .into_iter()
    .filter_map(|(name, has)| has.then_some(name))
    .collect()
}

/// The board page's address, such as `planning-board`.
pub fn slug_of(board: &str) -> String {
    board
        .split(|c: char| !c.is_alphanumeric())
        .filter(|word| !word.is_empty())
        .map(str::to_lowercase)
        .collect::<Vec<_>>()
        .join("-")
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
            listing_document_kinds: vec![],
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
    fn a_meeting_has_what_its_documents_and_flags_say_in_order() {
        let mut row = meeting(1, "2026-01-12", "Held", &["Planning Board"]);
        row.has_transcript = true;
        row.has_recording = true;
        let documents = ["minutes", "agenda_outline", "public_notice"].map(|kind| DocumentRow {
            meeting_id: 1,
            kind: kind.to_string(),
        });

        let entries = entries_from(&[row], &documents);

        assert_eq!(
            entries[0].has,
            ["agenda", "minutes", "recording", "transcript"]
        );
    }

    #[test]
    fn the_listing_alone_is_enough_to_flag_agenda_and_minutes() {
        let mut row = meeting(1, "2026-01-12", "Held", &["Planning Board"]);
        row.listing_document_kinds = vec!["agenda_package".into(), "minutes".into()];

        let entries = entries_from(&[row], &[]);

        assert_eq!(entries[0].has, ["agenda", "minutes"]);
    }

    #[test]
    fn a_meeting_without_a_date_is_never_held() {
        let mut row = meeting(1, "2026-01-12", "Held", &["Planning Board"]);
        row.starts_at = None;

        let boards = boards_from(&[row], today());

        assert!(boards[0].held_by_year.is_empty());
        assert_eq!(boards[0].last_held, None);
    }

    #[test]
    fn a_slug_is_lowercase_words_joined_by_hyphens() {
        assert_eq!(
            slug_of("Zoning Board of Adjustment"),
            "zoning-board-of-adjustment"
        );
    }
}
