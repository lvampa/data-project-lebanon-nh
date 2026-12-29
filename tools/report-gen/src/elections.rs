//! `elections.json`: turnout, city races and ballot questions, ward outlines, population and
//! the officials, in the shape of `electionsFileSchema` in `frontend/shared/lib/schemas.ts`
//! (on the UI branch until it merges).
//!
//! The database keeps everything the clerk's sheets offer. This file decides what is
//! published: turnout, races and questions for every election, a primary race's ballot, and
//! no candidate's party. A state election's figures are Lebanon's votes only.

use anyhow::{Result, bail};
use chrono::{NaiveDate, NaiveDateTime};
use serde::{Deserialize, Serialize};
use sqlx::PgPool;
use std::collections::BTreeMap;

use crate::ballots::{self, BallotRow};
use crate::officials::{self, OfficialsBlock};

const WARDS_JSON: &str = include_str!("../data/wards.json");
/// The places the page charts, in the order it lists them.
const PLACE_ORDER: [&str; 5] = [
    "Lebanon",
    "Grafton County",
    "New Hampshire",
    "Hanover",
    "Claremont",
];

#[derive(Debug, sqlx::FromRow)]
struct SheetRow {
    election_id: i32,
    election_date: NaiveDate,
    kind: String,
    label: String,
    sheet_id: i32,
    status: Option<String>,
    note: Option<String>,
    source_url: String,
    fetched_at: NaiveDateTime,
}

#[derive(Debug, sqlx::FromRow)]
struct TurnoutRow {
    sheet_id: i32,
    measure: String,
    ward_1: Option<i32>,
    ward_2: Option<i32>,
    ward_3: Option<i32>,
}

#[derive(Debug, sqlx::FromRow)]
struct RaceRow {
    election_kind: String,
    is_school: bool,
    sheet_id: i32,
    race_id: i32,
    office: String,
    kind: String,
    seats: Option<i32>,
    term: Option<String>,
    ballot: Option<String>,
    candidate: String,
    is_write_in: bool,
    ward_1: Option<i32>,
    ward_2: Option<i32>,
    ward_3: Option<i32>,
}

#[derive(Debug, sqlx::FromRow)]
struct PopulationRow {
    name: String,
    year: i32,
    population: i32,
}

#[derive(Debug, Serialize, PartialEq, Eq, Clone, Copy)]
pub struct WardCount {
    pub checklist: i32,
    pub ballots: i32,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct Race {
    pub office: String,
    pub seats: i32,
    pub term: String,
    // The party ballot of a primary race, such as "Democratic". Other races have none.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ballot: Option<String>,
    // Name and votes in Ward 1, 2 and 3. A ward the race was not on is null, not 0 votes.
    pub candidates: Vec<(String, [Option<i32>; 3])>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct Question {
    pub name: String,
    // The ballot's own wording. The sheets do not have it, so it is null until a sample
    // ballot is matched.
    pub text: Option<String>,
    // The share of yes votes needed: the ballot's, or failing that the sheet heading's.
    // "majority" is 0.5 and "3/5" is 0.6.
    pub threshold: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub threshold_source: Option<&'static str>,
    pub yes: [Option<i32>; 3],
    pub no: [Option<i32>; 3],
    /// "city", "school" or "state". A state question's votes are Lebanon's only.
    pub body: &'static str,
    // Written by AI and not verified. Only written beside `text`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ai_title: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ai_summary: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub effective: Option<String>,
    // Only figures printed on the ballot.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cost: Option<Cost>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub recommendations: Vec<Recommendation>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source: Option<BallotSource>,
}

#[derive(Debug, Serialize, Deserialize, PartialEq)]
pub struct Cost {
    pub amount: i32,
    pub funding: String,
    pub from_taxes: bool,
}

#[derive(Debug, Serialize, Deserialize, PartialEq)]
pub struct Recommendation {
    pub by: String,
    pub yes: i32,
    pub no: i32,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct BallotSource {
    pub url: String,
    pub page: Option<i32>,
}

#[derive(Debug, Serialize, PartialEq)]
#[allow(clippy::struct_field_names)]
pub struct Source {
    pub label: String,
    pub source_url: String,
    pub fetched_at: NaiveDateTime,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct Election {
    pub date: String,
    pub kind: String,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub preliminary: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub wards: Option<[WardCount; 3]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub missing: Option<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub races: Vec<Race>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub questions: Vec<Question>,
    pub sources: Vec<Source>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct Place {
    pub name: String,
    pub values: Vec<i32>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct Population {
    pub years: Vec<i32>,
    pub places: Vec<Place>,
}

#[derive(Debug, Serialize)]
pub struct ElectionsFile {
    pub elections: Vec<Election>,
    pub wards: BTreeMap<String, Vec<[f64; 2]>>,
    pub population: Population,
    pub officials: OfficialsBlock,
}

pub async fn build(pool: &PgPool) -> Result<ElectionsFile> {
    let sheets = sqlx::query_as::<_, SheetRow>(include_str!("elections_sql/election_sheets.sql"))
        .fetch_all(pool)
        .await?;
    let turnout =
        sqlx::query_as::<_, TurnoutRow>(include_str!("elections_sql/election_turnout.sql"))
            .fetch_all(pool)
            .await?;
    let races = sqlx::query_as::<_, RaceRow>(include_str!("elections_sql/election_races.sql"))
        .fetch_all(pool)
        .await?;
    let population =
        sqlx::query_as::<_, PopulationRow>(include_str!("elections_sql/population.sql"))
            .fetch_all(pool)
            .await?;
    let ballot_rows =
        sqlx::query_as::<_, BallotRow>(include_str!("elections_sql/ballot_questions.sql"))
            .fetch_all(pool)
            .await?;
    let mut elections = elections_from(&sheets, &turnout, &races);
    ballots::attach(&mut elections, &ballot_rows)?;
    let officials = officials::build(&elections, officials::today_in_new_york(chrono::Utc::now()));
    Ok(ElectionsFile {
        elections,
        wards: serde_json::from_str(WARDS_JSON)?,
        population: population_from(&population)?,
        officials,
    })
}

fn elections_from(sheets: &[SheetRow], turnout: &[TurnoutRow], races: &[RaceRow]) -> Vec<Election> {
    let mut by_election: Vec<(i32, Vec<&SheetRow>)> = Vec::new();
    for sheet in sheets {
        match by_election.last_mut() {
            Some((id, group)) if *id == sheet.election_id => group.push(sheet),
            _ => by_election.push((sheet.election_id, vec![sheet])),
        }
    }
    by_election
        .into_iter()
        .map(|(_, group)| election_from(&group, turnout, races))
        .collect()
}

/// One sheet for each label. If the clerk posts the final results at a new link beside the
/// preliminary ones, the final sheet is kept, and failing that the newest fetch. Keeping
/// both would count the same votes twice.
fn one_per_label<'a>(group: &[&'a SheetRow]) -> Vec<&'a SheetRow> {
    let rank = |sheet: &SheetRow| (sheet.status.as_deref() == Some("final"), sheet.fetched_at);
    let mut kept: Vec<&SheetRow> = Vec::new();
    for sheet in group {
        match kept.iter().position(|other| other.label == sheet.label) {
            Some(at) if rank(sheet) > rank(kept[at]) => kept[at] = sheet,
            Some(_) => {}
            None => kept.push(sheet),
        }
    }
    kept
}

fn election_from(all: &[&SheetRow], turnout: &[TurnoutRow], races: &[RaceRow]) -> Election {
    let group = &one_per_label(all);
    let first = group[0];
    let (wards, missing) = match ward_counts(group, turnout) {
        Ok(wards) => (Some(wards), None),
        Err(reason) => (None, Some(reason)),
    };
    let sheet_ids: Vec<i32> = group.iter().map(|sheet| sheet.sheet_id).collect();
    let rows: Vec<&RaceRow> = races
        .iter()
        .filter(|row| sheet_ids.contains(&row.sheet_id))
        .collect();
    let mut notes: Vec<&str> = Vec::new();
    for note in group.iter().filter_map(|sheet| sheet.note.as_deref()) {
        if !notes.contains(&note) {
            notes.push(note);
        }
    }
    Election {
        date: first.election_date.to_string(),
        kind: first.kind.clone(),
        preliminary: group
            .iter()
            .any(|sheet| sheet.status.as_deref() == Some("preliminary")),
        note: (!notes.is_empty()).then(|| notes.join(" | ")),
        wards,
        missing,
        races: races_from(&rows),
        questions: questions_from(&rows),
        sources: group
            .iter()
            .map(|sheet| Source {
                label: sheet.label.clone(),
                source_url: sheet.source_url.clone(),
                fetched_at: sheet.fetched_at,
            })
            .collect(),
    }
}

/// The ward counts of the first sheet that has all six, or why none does.
fn ward_counts(
    group: &[&SheetRow],
    turnout: &[TurnoutRow],
) -> std::result::Result<[WardCount; 3], String> {
    let mut reason = "Its results sheet has no registered-voter or ballots-cast rows.".to_string();
    for sheet in group {
        let find = |measure: &str| {
            turnout
                .iter()
                .find(|row| row.sheet_id == sheet.sheet_id && row.measure == measure)
        };
        let (Some(checklist), Some(ballots)) = (find("checklist"), find("ballots")) else {
            if find("checklist").is_some() || find("ballots").is_some() {
                reason = "Its results sheet has incomplete ward counts.".to_string();
            }
            continue;
        };
        let checklist_wards = [checklist.ward_1, checklist.ward_2, checklist.ward_3];
        let ballot_wards = [ballots.ward_1, ballots.ward_2, ballots.ward_3];
        if let (Some(c), Some(b)) = (all_present(checklist_wards), all_present(ballot_wards)) {
            if c.iter().all(|n| *n > 0) {
                return Ok([0, 1, 2].map(|i| WardCount {
                    checklist: c[i],
                    ballots: b[i],
                }));
            }
            reason = "Its results sheet shows zero registered voters and ballots cast.".to_string();
        } else if checklist_wards.iter().all(Option::is_none) {
            reason = "Its results sheet leaves registered voters blank.".to_string();
        } else {
            reason = "Its results sheet has incomplete ward counts.".to_string();
        }
    }
    Err(reason)
}

fn all_present(values: [Option<i32>; 3]) -> Option<[i32; 3]> {
    Some([values[0]?, values[1]?, values[2]?])
}

/// Rows of one race are next to each other, so a change of race id starts a new group.
fn grouped<'a>(rows: &[&'a RaceRow], kind: &str) -> Vec<Vec<&'a RaceRow>> {
    let mut groups: Vec<Vec<&RaceRow>> = Vec::new();
    for row in rows.iter().filter(|row| row.kind == kind) {
        match groups.last_mut() {
            Some(group) if group[0].race_id == row.race_id => group.push(row),
            _ => groups.push(vec![row]),
        }
    }
    groups
}

fn wards_of(row: &RaceRow) -> [Option<i32>; 3] {
    [row.ward_1, row.ward_2, row.ward_3]
}

fn races_from(rows: &[&RaceRow]) -> Vec<Race> {
    grouped(rows, "office")
        .into_iter()
        .map(|group| Race {
            office: group[0].office.clone(),
            seats: group[0].seats.unwrap_or(1),
            term: group[0].term.clone().unwrap_or_default(),
            // A side-by-side city sheet names its ballots too, but only a primary's is a party.
            ballot: group[0]
                .ballot
                .clone()
                .filter(|_| matches!(group[0].election_kind.as_str(), "primary" | "presidential")),
            candidates: group
                .iter()
                .map(|row| (candidate_name(row), wards_of(row)))
                .collect(),
        })
        .collect()
}

/// The sheets spell a write-in row "Write-In", "Write-Ins*" and "Write -Ins". The page
/// looks for one spelling. A named write-in keeps its name.
fn candidate_name(row: &RaceRow) -> String {
    let plain: String = row
        .candidate
        .chars()
        .filter(char::is_ascii_alphabetic)
        .collect::<String>()
        .to_lowercase();
    if row.is_write_in && (plain == "writein" || plain == "writeins") {
        "Write-in".to_string()
    } else {
        row.candidate.clone()
    }
}

fn questions_from(rows: &[&RaceRow]) -> Vec<Question> {
    grouped(rows, "question")
        .into_iter()
        .filter_map(|group| {
            let side = |answer: &str| {
                group
                    .iter()
                    .find(|row| row.candidate.eq_ignore_ascii_case(answer))
                    .map(|row| wards_of(row))
            };
            let threshold = threshold_of(&group[0].office);
            Some(Question {
                name: question_name(&group[0].office),
                text: None,
                threshold,
                threshold_source: threshold.map(|_| "sheet"),
                yes: side("yes")?,
                no: side("no")?,
                body: question_body(group[0]),
                ai_title: None,
                ai_summary: None,
                effective: None,
                cost: None,
                recommendations: Vec::new(),
                source: None,
            })
        })
        .collect()
}

/// A school sheet's questions are school articles, a city sheet's are the city's, and a
/// question on a state election's sheet is a state question.
fn question_body(row: &RaceRow) -> &'static str {
    match (row.election_kind.as_str(), row.is_school) {
        ("city", true) => "school",
        ("city", false) => "city",
        _ => "state",
    }
}

/// "ARTICLE 2 - (requires majority vote to pass)" is "ARTICLE 2".
fn question_name(office: &str) -> String {
    let end = office.find([' ', '(']).map_or(office.len(), |_| {
        office
            .find(" - ")
            .or_else(|| office.find(" ("))
            .or_else(|| office.find("  "))
            .unwrap_or(office.len())
    });
    office[..end].trim().to_string()
}

/// The share of yes votes the heading asks for, when it says.
pub fn threshold_of(office: &str) -> Option<f64> {
    let lowered = office.to_lowercase();
    // A fraction first, because "3/5 majority" is a common phrase.
    if lowered.contains("3/5") || lowered.contains("three-fifths") {
        Some(0.6)
    } else if lowered.contains("2/3") || lowered.contains("two-thirds") {
        Some(2.0 / 3.0)
    } else if lowered.contains("majority") {
        Some(0.5)
    } else {
        None
    }
}

fn population_from(rows: &[PopulationRow]) -> Result<Population> {
    let mut years: Vec<i32> = rows.iter().map(|row| row.year).collect();
    years.sort_unstable();
    years.dedup();
    let mut places = Vec::new();
    for name in PLACE_ORDER {
        let by_year: BTreeMap<i32, i32> = rows
            .iter()
            .filter(|row| row.name == name)
            .map(|row| (row.year, row.population))
            .collect();
        if by_year.is_empty() {
            continue;
        }
        let mut values = Vec::new();
        for year in &years {
            let Some(value) = by_year.get(year) else {
                bail!("{name} has no population for {year}");
            };
            values.push(*value);
        }
        places.push(Place {
            name: name.to_string(),
            values,
        });
    }
    Ok(Population { years, places })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sheet(election_id: i32, sheet_id: i32, date: &str, kind: &str) -> SheetRow {
        SheetRow {
            election_id,
            election_date: date.parse().unwrap(),
            kind: kind.to_string(),
            label: format!("Results {sheet_id}"),
            sheet_id,
            status: None,
            note: None,
            source_url: "https://www.lebanonnh.gov/1".to_string(),
            fetched_at: "2026-12-01T07:00:00".parse().unwrap(),
        }
    }

    fn turnout(sheet_id: i32, measure: &str, wards: [Option<i32>; 3]) -> TurnoutRow {
        TurnoutRow {
            sheet_id,
            measure: measure.to_string(),
            ward_1: wards[0],
            ward_2: wards[1],
            ward_3: wards[2],
        }
    }

    fn full(sheet_id: i32) -> Vec<TurnoutRow> {
        vec![
            turnout(sheet_id, "checklist", [Some(3000), Some(3100), Some(3200)]),
            turnout(sheet_id, "ballots", [Some(300), Some(310), Some(320)]),
        ]
    }

    fn row(race_id: i32, office: &str, kind: &str, candidate: &str, wards: [i32; 3]) -> RaceRow {
        RaceRow {
            election_kind: "city".to_string(),
            is_school: false,
            sheet_id: 1,
            race_id,
            office: office.to_string(),
            kind: kind.to_string(),
            seats: Some(2),
            term: Some("3 year term".to_string()),
            ballot: None,
            candidate: candidate.to_string(),
            is_write_in: candidate.to_lowercase().starts_with("write"),
            ward_1: Some(wards[0]),
            ward_2: Some(wards[1]).filter(|n| *n != 0),
            ward_3: Some(wards[2]),
        }
    }

    #[test]
    fn an_election_with_all_six_counts_has_wards_and_no_reason() {
        let sheets = vec![sheet(1, 1, "2024-03-12", "city")];

        let elections = elections_from(&sheets, &full(1), &[]);

        let wards = elections[0].wards.unwrap();
        assert_eq!(
            wards[0],
            WardCount {
                checklist: 3000,
                ballots: 300
            }
        );
        assert_eq!(
            wards[2],
            WardCount {
                checklist: 3200,
                ballots: 320
            }
        );
        assert_eq!(elections[0].missing, None);
    }

    #[test]
    fn an_election_with_no_turnout_rows_says_so() {
        let sheets = vec![sheet(1, 1, "2016-02-09", "presidential")];

        let elections = elections_from(&sheets, &[], &[]);

        assert_eq!(elections[0].wards, None);
        assert_eq!(
            elections[0].missing.as_deref(),
            Some("Its results sheet has no registered-voter or ballots-cast rows.")
        );
    }

    #[test]
    fn blank_registered_voters_are_a_missing_election_not_zero() {
        let sheets = vec![sheet(1, 1, "2024-01-23", "presidential")];
        let rows = vec![
            turnout(1, "checklist", [None, None, None]),
            turnout(1, "ballots", [Some(1254), Some(1254), Some(1177)]),
        ];

        let elections = elections_from(&sheets, &rows, &[]);

        assert_eq!(
            elections[0].missing.as_deref(),
            Some("Its results sheet leaves registered voters blank.")
        );
    }

    #[test]
    fn zeros_in_every_ward_are_a_missing_election() {
        let sheets = vec![sheet(1, 1, "2024-09-10", "primary")];
        let rows = vec![
            turnout(1, "checklist", [Some(0), Some(0), Some(0)]),
            turnout(1, "ballots", [Some(0), Some(0), Some(0)]),
        ];

        let elections = elections_from(&sheets, &rows, &[]);

        assert_eq!(
            elections[0].missing.as_deref(),
            Some("Its results sheet shows zero registered voters and ballots cast.")
        );
    }

    #[test]
    fn the_municipal_sheet_wins_over_the_school_sheet_of_the_same_day() {
        let sheets = vec![
            sheet(1, 1, "2024-03-12", "city"),
            sheet(1, 2, "2024-03-12", "city"),
        ];
        let mut rows = full(1);
        rows.push(turnout(2, "checklist", [Some(1), Some(1), Some(1)]));
        rows.push(turnout(2, "ballots", [Some(1), Some(1), Some(1)]));

        let elections = elections_from(&sheets, &rows, &[]);

        assert_eq!(elections.len(), 1);
        assert_eq!(elections[0].wards.unwrap()[0].ballots, 300);
        assert_eq!(elections[0].sources.len(), 2);
    }

    #[test]
    fn march_2024_shows_the_municipal_908_not_the_school_909() {
        let sheets = vec![
            sheet(1, 1, "2024-03-12", "city"),
            sheet(1, 2, "2024-03-12", "city"),
        ];
        let mut rows = vec![
            turnout(1, "checklist", [Some(2994), Some(2943), Some(3056)]),
            turnout(1, "ballots", [Some(313), Some(314), Some(281)]),
        ];
        rows.push(turnout(
            2,
            "checklist",
            [Some(2994), Some(2943), Some(3056)],
        ));
        rows.push(turnout(2, "ballots", [Some(313), Some(314), Some(282)]));

        let elections = elections_from(&sheets, &rows, &[]);

        let ballots: i32 = elections[0].wards.unwrap().iter().map(|w| w.ballots).sum();
        assert_eq!(ballots, 908);
    }

    #[test]
    fn a_final_sheet_at_a_new_link_replaces_the_preliminary_one_with_the_same_label() {
        let mut preliminary = sheet(1, 1, "2024-03-12", "city");
        preliminary.status = Some("preliminary".to_string());
        let mut final_sheet = sheet(1, 2, "2024-03-12", "city");
        final_sheet.status = Some("final".to_string());
        final_sheet.label.clone_from(&preliminary.label);
        let sheets = vec![preliminary, final_sheet];
        let rows = vec![
            row(7, "Moderator", "office", "Bob Example", [5, 6, 7]),
            RaceRow {
                sheet_id: 2,
                ..row(8, "Moderator", "office", "Bob Example", [5, 6, 7])
            },
        ];

        let elections = elections_from(&sheets, &full(2), &rows);

        assert!(!elections[0].preliminary);
        assert_eq!(elections[0].races.len(), 1);
        assert_eq!(elections[0].sources.len(), 1);
    }

    #[test]
    fn a_sheet_with_no_counts_falls_through_to_one_that_has_them() {
        let sheets = vec![
            sheet(1, 1, "2024-03-12", "city"),
            sheet(1, 2, "2024-03-12", "city"),
        ];

        let elections = elections_from(&sheets, &full(2), &[]);

        assert!(elections[0].wards.is_some());
    }

    #[test]
    fn preliminary_and_notes_come_from_any_sheet_of_the_election() {
        let mut school = sheet(1, 2, "2024-03-12", "city");
        school.status = Some("preliminary".to_string());
        school.note = Some("Revised after Recount".to_string());
        let sheets = vec![sheet(1, 1, "2024-03-12", "city"), school];

        let elections = elections_from(&sheets, &full(1), &[]);

        assert!(elections[0].preliminary);
        assert_eq!(elections[0].note.as_deref(), Some("Revised after Recount"));
    }

    #[test]
    fn sheets_of_two_days_make_two_elections_in_order() {
        let sheets = vec![
            sheet(1, 1, "2015-03-10", "city"),
            sheet(2, 2, "2016-09-13", "primary"),
        ];

        let elections = elections_from(&sheets, &[], &[]);

        let dates: Vec<&str> = elections.iter().map(|e| e.date.as_str()).collect();
        assert_eq!(dates, ["2015-03-10", "2016-09-13"]);
    }

    #[test]
    fn races_keep_candidates_in_order_with_blank_wards_as_null() {
        let sheets = vec![sheet(1, 1, "2024-03-12", "city")];
        let rows = vec![
            row(
                7,
                "Councilor At-Large",
                "office",
                "Ann Example",
                [10, 20, 30],
            ),
            row(7, "Councilor At-Large", "office", "Write-Ins*", [1, 0, 2]),
            row(8, "Moderator", "office", "Bob Example", [5, 6, 7]),
        ];

        let elections = elections_from(&sheets, &full(1), &rows);

        let races = &elections[0].races;
        assert_eq!(races.len(), 2);
        assert_eq!(races[0].office, "Councilor At-Large");
        assert_eq!(races[0].seats, 2);
        assert_eq!(races[0].term, "3 year term");
        assert_eq!(
            races[0].candidates[0],
            ("Ann Example".to_string(), [Some(10), Some(20), Some(30)])
        );
        // A write-in row of any spelling is the one the page looks for.
        assert_eq!(
            races[0].candidates[1],
            ("Write-in".to_string(), [Some(1), None, Some(2)])
        );
    }

    #[test]
    fn a_named_write_in_keeps_its_name() {
        let named = row(1, "Councilor", "office", "Write-in: Someone", [0, 4, 0]);

        assert_eq!(candidate_name(&named), "Write-in: Someone");
    }

    #[test]
    fn a_ballot_question_has_yes_and_no_by_ward_and_a_threshold_from_its_heading() {
        let sheets = vec![sheet(1, 1, "2021-03-09", "city")];
        let rows = vec![
            row(
                3,
                "ARTICLE 2 - (requires majority vote to pass)",
                "question",
                "YES",
                [425, 422, 416],
            ),
            row(
                3,
                "ARTICLE 2 - (requires majority vote to pass)",
                "question",
                "NO",
                [235, 254, 264],
            ),
        ];

        let elections = elections_from(&sheets, &full(1), &rows);

        let question = &elections[0].questions[0];
        assert_eq!(question.name, "ARTICLE 2");
        assert_eq!(question.yes, [Some(425), Some(422), Some(416)]);
        assert_eq!(question.no, [Some(235), Some(254), Some(264)]);
        assert_eq!(question.threshold, Some(0.5));
        assert_eq!(question.text, None);
        assert_eq!(elections[0].races, []);
    }

    #[test]
    fn a_state_election_keeps_its_races_and_a_primary_keeps_its_ballot() {
        let sheets = vec![
            sheet(1, 1, "2026-09-08", "primary"),
            sheet(2, 2, "2026-11-03", "general"),
            sheet(3, 3, "2027-03-09", "city"),
        ];
        let primary = |race_id: i32, ballot: &str| RaceRow {
            election_kind: "primary".to_string(),
            ballot: Some(ballot.to_string()),
            ..row(race_id, "Governor", "office", "Candidate A", [5, 6, 7])
        };
        let general = RaceRow {
            election_kind: "general".to_string(),
            sheet_id: 2,
            ..row(3, "Governor", "office", "Candidate B", [8, 9, 10])
        };
        let city_ballot = RaceRow {
            ballot: Some("City".to_string()),
            sheet_id: 3,
            ..row(4, "Ward 1 Councilor", "office", "Candidate C", [1, 1, 1])
        };
        let rows = vec![
            primary(1, "Democratic"),
            primary(2, "Republican"),
            general,
            city_ballot,
        ];

        let elections = elections_from(&sheets, &full(1), &rows);

        let ballots: Vec<Option<&str>> = elections[0]
            .races
            .iter()
            .map(|r| r.ballot.as_deref())
            .collect();
        assert_eq!(ballots, [Some("Democratic"), Some("Republican")]);
        assert_eq!(elections[1].races.len(), 1);
        assert_eq!(elections[1].races[0].ballot, None);
        assert_eq!(elections[2].races[0].ballot, None);
    }

    #[test]
    fn a_questions_body_comes_from_its_sheet_and_election() {
        let sheets = vec![
            sheet(1, 1, "2021-03-09", "city"),
            sheet(2, 2, "2022-11-08", "general"),
        ];
        let school = RaceRow {
            is_school: true,
            ..row(3, "ARTICLE 2", "question", "YES", [4, 4, 4])
        };
        let school_no = RaceRow {
            candidate: "NO".to_string(),
            ..row(3, "ARTICLE 2", "question", "NO", [1, 1, 1])
        };
        let state = |candidate: &str| RaceRow {
            election_kind: "general".to_string(),
            sheet_id: 2,
            ..row(9, "Question 1", "question", candidate, [3, 3, 3])
        };
        let rows = vec![school, school_no, state("Yes"), state("No")];

        let elections = elections_from(&sheets, &full(1), &rows);

        assert_eq!(elections[0].questions[0].body, "school");
        assert_eq!(elections[1].questions[0].body, "state");
    }

    #[test]
    fn a_sheet_threshold_says_where_it_came_from_and_none_has_no_source() {
        let sheets = vec![sheet(1, 1, "2021-03-09", "city")];
        let both = |name: &str| {
            vec![
                row(3, name, "question", "YES", [4, 4, 4]),
                row(3, name, "question", "NO", [1, 1, 1]),
            ]
        };

        let with = elections_from(
            &sheets,
            &full(1),
            &both("ARTICLE 2 (majority vote required)"),
        );
        let without = elections_from(&sheets, &full(1), &both("Charter Amendment"));

        assert_eq!(with[0].questions[0].threshold_source, Some("sheet"));
        assert_eq!(without[0].questions[0].threshold_source, None);
    }

    #[test]
    fn question_names_and_thresholds_read_the_heading() {
        assert_eq!(question_name("Charter Amendment"), "Charter Amendment");
        assert_eq!(
            question_name("ARTICLE 2  (majority vote required)"),
            "ARTICLE 2"
        );
        assert_eq!(question_name("Zoning Amendment #1"), "Zoning Amendment #1");
        assert_eq!(threshold_of("Charter Amendment"), None);
        assert_eq!(threshold_of("ARTICLE 5 (3/5 vote required)"), Some(0.6));
        assert_eq!(threshold_of("ARTICLE 6 (3/5 majority)"), Some(0.6));
    }

    #[test]
    fn the_file_has_no_party_field() {
        let sheets = vec![sheet(1, 1, "2024-03-12", "city")];
        let rows = vec![row(7, "Moderator", "office", "Bob Example", [5, 6, 7])];

        let json = serde_json::to_string(&elections_from(&sheets, &full(1), &rows)).unwrap();

        assert!(!json.contains("party"));
    }

    fn population_row(name: &str, year: i32, population: i32) -> PopulationRow {
        PopulationRow {
            name: name.to_string(),
            year,
            population,
        }
    }

    #[test]
    fn population_lines_up_each_place_on_the_shared_years_in_page_order() {
        let rows = vec![
            population_row("Hanover", 2010, 11000),
            population_row("Hanover", 2011, 11100),
            population_row("Lebanon", 2010, 13000),
            population_row("Lebanon", 2011, 13100),
        ];

        let population = population_from(&rows).unwrap();

        assert_eq!(population.years, [2010, 2011]);
        assert_eq!(population.places[0].name, "Lebanon");
        assert_eq!(population.places[0].values, [13000, 13100]);
        assert_eq!(population.places[1].name, "Hanover");
    }

    #[test]
    fn a_place_with_a_missing_year_fails_the_export() {
        let rows = vec![
            population_row("Lebanon", 2010, 13000),
            population_row("Lebanon", 2011, 13100),
            population_row("Hanover", 2010, 11000),
        ];

        assert!(population_from(&rows).is_err());
    }

    #[test]
    fn no_population_rows_give_an_empty_series() {
        let population = population_from(&[]).unwrap();

        assert!(population.years.is_empty() && population.places.is_empty());
    }

    #[test]
    fn the_checked_in_ward_outlines_are_three_closed_rings() {
        let wards: BTreeMap<String, Vec<[f64; 2]>> = serde_json::from_str(WARDS_JSON).unwrap();

        assert_eq!(wards.keys().collect::<Vec<_>>(), ["1", "2", "3"]);
        for ring in wards.values() {
            assert!(ring.len() > 3);
            assert_eq!(ring.first(), ring.last());
        }
    }
}
