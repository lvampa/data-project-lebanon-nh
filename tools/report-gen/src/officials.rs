//! The `officials` block of `elections.json`: who holds each elected seat, from the winners of
//! the city's races plus a hand-kept overrides file.
//!
//! The sheets say who won. They do not say who is the mayor, who resigned, or who was
//! appointed, so those come from `data/officials_overrides.json`. `check-export` compares the
//! result with the city's council page.

use chrono::{Datelike, NaiveDate, Weekday};
use serde::{Deserialize, Serialize};

use crate::elections::{Election, Race};

const OVERRIDES_JSON: &str = include_str!("../data/officials_overrides.json");
const WRITE_IN: &str = "Write-in";
const WORDS: [(&str, i32); 3] = [("one", 1), ("two", 2), ("three", 3)];

#[derive(Debug, Serialize, Deserialize, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Body {
    #[serde(rename = "City Council")]
    CityCouncil,
    #[serde(rename = "School Board")]
    SchoolBoard,
    #[serde(rename = "Library Board of Trustees")]
    Library,
    #[serde(rename = "Ward officers")]
    WardOfficers,
}

#[derive(Debug, Serialize, Clone, Copy, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum How {
    Elected,
    Appointed,
    WriteIn,
    Vacant,
}

#[derive(Debug, Serialize, PartialEq, Clone)]
pub struct RaceLink {
    pub date: String,
    pub office: String,
    pub margin: Option<i32>,
    pub uncontested: bool,
    /// Which race it is among those with the same office in the election, from 1. Left out
    /// for the first, so the page's "-2" anchors land.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub position: Option<usize>,
}

#[derive(Debug, Serialize, PartialEq, Clone)]
pub struct Official {
    pub body: Body,
    pub seat: String,
    pub holder: Option<String>,
    pub role: Option<String>,
    /// YYYY-MM.
    pub term_ends: Option<String>,
    pub how: How,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub since: Option<String>,
    pub race: Option<RaceLink>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct OfficialsBlock {
    pub as_of: String,
    pub officials: Vec<Official>,
}

#[derive(Debug, Deserialize, Default)]
pub struct Overrides {
    #[serde(default)]
    pub roles: Vec<RoleOverride>,
    #[serde(default)]
    pub departures: Vec<Departure>,
    #[serde(default)]
    pub appointments: Vec<Appointment>,
}

#[derive(Debug, Deserialize)]
pub struct RoleOverride {
    pub body: Body,
    pub holder: String,
    pub role: String,
}

#[derive(Debug, Deserialize)]
pub struct Departure {
    pub body: Body,
    pub holder: String,
    /// YYYY-MM-DD.
    pub on: String,
    pub note: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct Appointment {
    pub body: Body,
    /// The seat, when the appointment does not replace a departed holder.
    pub seat: Option<String>,
    pub holder: String,
    /// The departed holder whose seat this fills.
    pub replaces: Option<String>,
    /// YYYY-MM.
    pub since: Option<String>,
    /// YYYY-MM. Left out to keep the seat's own term end.
    pub term_ends: Option<String>,
    pub note: Option<String>,
}

pub fn checked_in_overrides() -> serde_json::Result<Overrides> {
    serde_json::from_str(OVERRIDES_JSON)
}

/// The body and seat an office spelling stands for. The sheets spell the same office many
/// ways ("Councilors At-Large", "Ward 1 Sup. Of Checklist"). An office this does not know is
/// not an elected seat the page lists, so it gives None.
pub fn classify(office: &str) -> Option<(Body, String)> {
    let lowered = office.to_lowercase();
    let ward = lowered
        .split("ward ")
        .nth(1)
        .and_then(|rest| rest.chars().next())
        .filter(char::is_ascii_digit);
    let compact: String = lowered.chars().filter(char::is_ascii_alphabetic).collect();
    if compact.contains("librarybo") && compact.contains("trustee") {
        return Some((Body::Library, "Trustee".to_string()));
    }
    if compact == "schoolboard" {
        return Some((Body::SchoolBoard, "Member".to_string()));
    }
    if compact.contains("executive") {
        return None;
    }
    if compact.contains("councilor") {
        return match ward {
            Some(n) => Some((Body::CityCouncil, format!("Ward {n}"))),
            None if compact.contains("atlarge") => {
                Some((Body::CityCouncil, "At-large".to_string()))
            }
            None => None,
        };
    }
    let n = ward?;
    if compact.contains("moderator") {
        Some((Body::WardOfficers, format!("Ward {n} Moderator")))
    } else if compact.contains("checklist") {
        Some((
            Body::WardOfficers,
            format!("Ward {n} Supervisor of the Checklist"),
        ))
    } else if compact.ends_with("clerk") {
        Some((Body::WardOfficers, format!("Ward {n} Clerk")))
    } else {
        None
    }
}

/// The years in "2 year term", "3 Yr Term" or "two year term". None when the text has none.
pub fn term_years(term: &str) -> Option<i32> {
    let lowered = term.to_lowercase();
    if !(lowered.contains("yr") || lowered.contains("year")) {
        return None;
    }
    let digits: String = lowered
        .chars()
        .skip_while(|c| !c.is_ascii_digit())
        .take_while(char::is_ascii_digit)
        .collect();
    digits.parse().ok().or_else(|| {
        WORDS
            .iter()
            .find(|(word, _)| lowered.contains(word))
            .map(|(_, years)| *years)
    })
}

/// YYYY-MM of the end of a term that starts at the election on `date`.
pub fn term_end(date: NaiveDate, years: i32) -> String {
    format!("{:04}-{:02}", date.year() + years, date.month())
}

/// A term ends at the city election in its last month, the second Tuesday of March.
fn term_has_ended(term_ends: &str, as_of: NaiveDate) -> bool {
    let (Some(year), Some(month)) = (
        term_ends.get(..4).and_then(|y| y.parse::<i32>().ok()),
        term_ends.get(5..7).and_then(|m| m.parse::<u32>().ok()),
    ) else {
        return true;
    };
    NaiveDate::from_weekday_of_month_opt(year, month, Weekday::Tue, 2)
        .is_none_or(|election_day| as_of >= election_day)
}

#[derive(Debug, PartialEq)]
pub struct CandidateRow {
    pub name: String,
    pub total: i32,
    pub write_in: bool,
    pub won: bool,
}

#[derive(Debug, PartialEq)]
pub struct RaceSummary {
    pub ordered: Vec<CandidateRow>,
    pub uncontested: bool,
    pub margin: Option<i32>,
    /// Votes for the unnamed write-in row.
    pub write_in_votes: i32,
}

fn sum(votes: &[Option<i32>; 3]) -> i32 {
    votes.iter().map(|v| v.unwrap_or(0)).sum()
}

/// A race's candidates, most votes first. The unnamed write-in row is a sum of many names, so
/// it goes last and cannot win. The top `seats` of the others won, except those tied with the
/// first to miss out.
pub fn summarize_race(race: &Race) -> RaceSummary {
    let seats = usize::try_from(race.seats).unwrap_or(1);
    let mut named: Vec<(&str, i32)> = Vec::new();
    let mut write_in_votes = 0;
    let mut write_in_rows = Vec::new();
    for (name, wards) in &race.candidates {
        if name == WRITE_IN {
            write_in_votes += sum(wards);
            write_in_rows.push(CandidateRow {
                name: name.clone(),
                total: sum(wards),
                write_in: true,
                won: false,
            });
        } else {
            named.push((name, sum(wards)));
        }
    }
    named.sort_by_key(|(_, total)| std::cmp::Reverse(*total));
    let first_out = named.get(seats).map(|(_, total)| *total);
    let mut ordered: Vec<CandidateRow> = named
        .iter()
        .enumerate()
        .map(|(place, (name, total))| CandidateRow {
            name: (*name).to_string(),
            total: *total,
            write_in: false,
            won: place < seats && first_out.is_none_or(|out| *total > out),
        })
        .collect();
    ordered.extend(write_in_rows);
    let margin = first_out.map(|out| named[seats - 1].1 - out);
    RaceSummary {
        ordered,
        uncontested: !named.is_empty() && named.len() <= seats,
        margin,
        write_in_votes,
    }
}

/// "Write-in: Bill Finn" is a named write-in, who can win like anyone else.
fn holder_name(candidate: &str) -> String {
    let lowered = candidate.to_lowercase();
    let stripped = if lowered.starts_with("write-in:") || lowered.starts_with("write in:") {
        &candidate[candidate.find(':').map_or(0, |i| i + 1)..]
    } else {
        candidate
    };
    stripped.trim().to_string()
}

/// Two spellings of a name are the same person when the first letter of the first name and the
/// last name agree: "Devin R. Wilkie" and "Devin Wilkie", "Doug" and "Douglas".
pub fn same_person(a: &str, b: &str) -> bool {
    fn key(name: &str) -> Option<(char, String)> {
        let words: Vec<String> = name
            .split_whitespace()
            .map(|w| w.chars().filter(|c| c.is_alphabetic()).collect::<String>())
            .map(|w| w.to_lowercase())
            .filter(|w| !w.is_empty())
            .collect();
        Some((words.first()?.chars().next()?, words.last()?.clone()))
    }
    matches!((key(a), key(b)), (Some(x), Some(y)) if x == y)
}

pub fn build(
    elections: &[Election],
    overrides: &Overrides,
    as_of: NaiveDate,
) -> (OfficialsBlock, Vec<String>) {
    let mut officials = elected_officials(elections, as_of);
    let warnings = apply_overrides(&mut officials, overrides);
    officials.sort_by(|a, b| {
        (a.body, seat_order(&a.seat), &a.seat, &a.holder).cmp(&(
            b.body,
            seat_order(&b.seat),
            &b.seat,
            &b.holder,
        ))
    });
    (
        OfficialsBlock {
            as_of: as_of.to_string(),
            officials,
        },
        warnings,
    )
}

fn seat_order(seat: &str) -> u8 {
    if seat == "At-large" { 9 } else { 0 }
}

fn elected_officials(elections: &[Election], as_of: NaiveDate) -> Vec<Official> {
    let mut found = Vec::new();
    for election in elections {
        let Ok(date) = election.date.parse::<NaiveDate>() else {
            continue;
        };
        let mut seen: Vec<&str> = Vec::new();
        for race in &election.races {
            let position = seen.iter().filter(|o| **o == race.office).count() + 1;
            seen.push(&race.office);
            let Some((body, seat)) = classify(&race.office) else {
                continue;
            };
            let Some(term_ends) = term_years(&race.term).map(|y| term_end(date, y)) else {
                continue;
            };
            if term_has_ended(&term_ends, as_of) {
                continue;
            }
            let link = |summary: &RaceSummary| RaceLink {
                date: election.date.clone(),
                office: race.office.clone(),
                margin: summary.margin,
                uncontested: summary.uncontested,
                position: (position > 1).then_some(position),
            };
            let summary = summarize_race(race);
            let winners: Vec<&CandidateRow> = summary.ordered.iter().filter(|c| c.won).collect();
            let seats = usize::try_from(race.seats).unwrap_or(1);
            let tied = summary.ordered.iter().filter(|c| !c.write_in).count() > seats
                && winners.len() < seats;
            for winner in &winners {
                found.push(Official {
                    body,
                    seat: seat.clone(),
                    holder: Some(holder_name(&winner.name)),
                    role: None,
                    term_ends: Some(term_ends.clone()),
                    how: How::Elected,
                    since: None,
                    race: Some(link(&summary)),
                    note: None,
                });
            }
            for _ in winners.len()..seats {
                let (how, note) = if tied {
                    (
                        How::Vacant,
                        Some("The vote was tied, and the sheet does not say how it was settled."),
                    )
                } else if summary.write_in_votes > 0 {
                    (
                        How::WriteIn,
                        Some("Filled by write-in. The clerk does not publish the name."),
                    )
                } else {
                    (How::Vacant, None)
                };
                found.push(Official {
                    body,
                    seat: seat.clone(),
                    holder: None,
                    role: None,
                    term_ends: Some(term_ends.clone()),
                    how,
                    since: None,
                    race: Some(link(&summary)),
                    note: note.map(str::to_string),
                });
            }
        }
    }
    found
}

/// Roles, departures and appointments from the file. An override that matches nobody is a
/// warning and changes nothing.
fn apply_overrides(officials: &mut Vec<Official>, overrides: &Overrides) -> Vec<String> {
    let mut warnings = Vec::new();
    for role in &overrides.roles {
        let body = role.body;
        match officials
            .iter_mut()
            .find(|o| o.body == body && holds(o, &role.holder))
        {
            Some(official) => official.role = Some(role.role.clone()),
            None => warnings.push(format!("role override matches no holder: {}", role.holder)),
        }
    }
    for departure in &overrides.departures {
        let body = departure.body;
        let Some(at) = officials
            .iter()
            .position(|o| o.body == body && holds(o, &departure.holder))
        else {
            warnings.push(format!("departure matches no holder: {}", departure.holder));
            continue;
        };
        let replacement = overrides.appointments.iter().find(|a| {
            a.body == body
                && a.replaces
                    .as_deref()
                    .is_some_and(|name| same_person(name, &departure.holder))
        });
        let left = &officials[at];
        officials[at] = match replacement {
            Some(appointment) => Official {
                body,
                seat: left.seat.clone(),
                holder: Some(appointment.holder.clone()),
                role: None,
                term_ends: appointment
                    .term_ends
                    .clone()
                    .or_else(|| left.term_ends.clone()),
                how: How::Appointed,
                since: appointment.since.clone(),
                race: None,
                note: appointment.note.clone(),
            },
            None => Official {
                body,
                seat: left.seat.clone(),
                holder: None,
                role: None,
                term_ends: left.term_ends.clone(),
                how: How::Vacant,
                since: departure.on.get(..7).map(str::to_string),
                race: None,
                note: departure.note.clone(),
            },
        };
    }
    for appointment in &overrides.appointments {
        let filled = appointment.replaces.is_some()
            && officials.iter().any(|o| {
                o.how == How::Appointed && o.holder.as_deref() == Some(&appointment.holder)
            });
        if filled {
            continue;
        }
        let Some(seat) = &appointment.seat else {
            warnings.push(format!(
                "appointment replaces nobody and names no seat: {}",
                appointment.holder
            ));
            continue;
        };
        officials.push(Official {
            body: appointment.body,
            seat: seat.clone(),
            holder: Some(appointment.holder.clone()),
            role: None,
            term_ends: appointment.term_ends.clone(),
            how: How::Appointed,
            since: appointment.since.clone(),
            race: None,
            note: appointment.note.clone(),
        });
    }
    warnings
}

fn holds(official: &Official, name: &str) -> bool {
    official
        .holder
        .as_deref()
        .is_some_and(|holder| same_person(holder, name))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::elections::Race;

    fn race(office: &str, seats: i32, term: &str, candidates: &[(&str, [Option<i32>; 3])]) -> Race {
        Race {
            office: office.to_string(),
            seats,
            term: term.to_string(),
            candidates: candidates
                .iter()
                .map(|(n, w)| (n.to_string(), *w))
                .collect(),
        }
    }

    fn election(date: &str, races: Vec<Race>) -> Election {
        Election {
            date: date.to_string(),
            kind: "city".to_string(),
            preliminary: false,
            note: None,
            wards: None,
            missing: Some("x".to_string()),
            races,
            questions: vec![],
            sources: vec![],
        }
    }

    fn day(text: &str) -> NaiveDate {
        text.parse().unwrap()
    }

    const NONE: Option<i32> = None;

    #[test]
    fn office_spellings_map_to_a_body_and_seat() {
        let cases = [
            ("Ward 1 Councilor", Some((Body::CityCouncil, "Ward 1"))),
            ("Councilors At-Large", Some((Body::CityCouncil, "At-large"))),
            ("Councilor At-Large", Some((Body::CityCouncil, "At-large"))),
            (
                "Library Board of Trustees",
                Some((Body::Library, "Trustee")),
            ),
            ("School Board", Some((Body::SchoolBoard, "Member"))),
            (
                "Ward 2 Moderator",
                Some((Body::WardOfficers, "Ward 2 Moderator")),
            ),
            (
                "Ward 3 Ward Clerk",
                Some((Body::WardOfficers, "Ward 3 Clerk")),
            ),
            (
                "Ward 1 Sup. Of Checklist",
                Some((Body::WardOfficers, "Ward 1 Supervisor of the Checklist")),
            ),
            ("Executive Councilor", None),
            ("School District Treasurer", None),
            ("State Representatives Grafton District 15", None),
        ];
        for (office, expected) in cases {
            let expected = expected.map(|(body, seat)| (body, seat.to_string()));
            assert_eq!(classify(office), expected, "{office}");
        }
    }

    #[test]
    fn terms_are_read_from_the_text_the_sheets_use() {
        assert_eq!(term_years("2 year term"), Some(2));
        assert_eq!(term_years("3 Yr Term"), Some(3));
        assert_eq!(term_years("two year term"), Some(2));
        assert_eq!(term_years(""), None);
        assert_eq!(term_years("unexpired term"), None);
        assert_eq!(term_end(day("2026-03-10"), 2), "2028-03");
    }

    #[test]
    fn the_top_seats_win_and_the_unnamed_write_in_row_cannot() {
        let r = race(
            "Ward 1 Councilor",
            1,
            "2 year term",
            &[
                ("Write-in", [Some(50), NONE, NONE]),
                ("Ada Example", [Some(10), NONE, NONE]),
                ("Bo Sample", [Some(7), NONE, NONE]),
            ],
        );

        let summary = summarize_race(&r);

        let won: Vec<&str> = summary
            .ordered
            .iter()
            .filter(|c| c.won)
            .map(|c| c.name.as_str())
            .collect();
        assert_eq!(won, ["Ada Example"]);
        assert_eq!(summary.margin, Some(3));
        assert!(!summary.uncontested);
        assert_eq!(summary.ordered.last().unwrap().name, "Write-in");
    }

    #[test]
    fn a_tie_for_the_last_seat_has_no_winner_and_no_margin_of_zero_hidden() {
        let r = race(
            "Ward 1 Councilor",
            1,
            "2 year term",
            &[
                ("Ada Example", [Some(5), NONE, NONE]),
                ("Bo Sample", [Some(5), NONE, NONE]),
            ],
        );

        let summary = summarize_race(&r);

        assert!(summary.ordered.iter().all(|c| !c.won));
        assert_eq!(summary.margin, Some(0));
    }

    #[test]
    fn a_race_with_fewer_names_than_seats_is_uncontested() {
        let r = race(
            "Library Board of Trustees",
            3,
            "3 year term",
            &[("Ada Example", [Some(5), NONE, NONE])],
        );

        assert!(summarize_race(&r).uncontested);
        assert_eq!(summarize_race(&r).margin, None);
    }

    #[test]
    fn a_race_of_only_write_ins_is_not_uncontested() {
        let r = race(
            "Ward 1 Moderator",
            1,
            "2 year term",
            &[("Write-in", [Some(3), NONE, NONE])],
        );

        assert!(!summarize_race(&r).uncontested);
    }

    #[test]
    fn current_winners_carry_their_term_end_and_race() {
        let elections = vec![election(
            "2026-03-10",
            vec![race(
                "Ward 1 Councilor",
                1,
                "2 year term",
                &[
                    ("Ada Example", [Some(10), NONE, NONE]),
                    ("Bo Sample", [Some(7), NONE, NONE]),
                ],
            )],
        )];

        let (block, warnings) = build(&elections, &Overrides::default(), day("2026-12-07"));

        assert!(warnings.is_empty());
        let official = &block.officials[0];
        assert_eq!(official.holder.as_deref(), Some("Ada Example"));
        assert_eq!(official.term_ends.as_deref(), Some("2028-03"));
        assert_eq!(official.how, How::Elected);
        let link = official.race.as_ref().unwrap();
        assert_eq!(
            (link.margin, link.uncontested, link.position),
            (Some(3), false, None)
        );
    }

    #[test]
    fn a_term_that_ended_is_not_listed_and_one_ending_this_march_is_until_election_day() {
        let elections = vec![election(
            "2025-03-11",
            vec![race(
                "Ward 1 Councilor",
                1,
                "2 year term",
                &[("Ada Example", [Some(10), NONE, NONE])],
            )],
        )];

        let before = build(&elections, &Overrides::default(), day("2027-03-01")).0;
        let after = build(&elections, &Overrides::default(), day("2027-03-09")).0;

        assert_eq!(before.officials.len(), 1);
        assert!(after.officials.is_empty());
    }

    #[test]
    fn a_race_with_no_term_text_is_not_listed() {
        let elections = vec![election(
            "2026-03-10",
            vec![race(
                "Ward 1 Councilor",
                1,
                "",
                &[("Ada Example", [Some(10), NONE, NONE])],
            )],
        )];

        assert!(
            build(&elections, &Overrides::default(), day("2026-12-07"))
                .0
                .officials
                .is_empty()
        );
    }

    #[test]
    fn a_repeated_office_in_one_election_counts_its_races_and_leaves_out_the_first() {
        let council = |name: &str| {
            race(
                "Ward 1 Councilor",
                1,
                "2 year term",
                &[(name, [Some(10), NONE, NONE])],
            )
        };
        let elections = vec![election(
            "2026-03-10",
            vec![council("Ada Example"), council("Bo Sample")],
        )];

        let officials = build(&elections, &Overrides::default(), day("2026-12-07"))
            .0
            .officials;

        let positions: Vec<(Option<&str>, Option<usize>)> = officials
            .iter()
            .map(|o| (o.holder.as_deref(), o.race.as_ref().unwrap().position))
            .collect();
        assert!(positions.contains(&(Some("Ada Example"), None)));
        assert!(positions.contains(&(Some("Bo Sample"), Some(2))));
    }

    #[test]
    fn a_seat_with_no_named_winner_is_write_in_or_vacant() {
        let elections = vec![election(
            "2026-03-10",
            vec![
                race(
                    "Ward 1 Moderator",
                    1,
                    "2 year term",
                    &[("Write-in", [Some(3), NONE, NONE])],
                ),
                race(
                    "Ward 2 Moderator",
                    1,
                    "2 year term",
                    &[("Write-in", [Some(0), NONE, NONE])],
                ),
            ],
        )];

        let officials = build(&elections, &Overrides::default(), day("2026-12-07"))
            .0
            .officials;

        assert_eq!(officials[0].how, How::WriteIn);
        assert_eq!(officials[0].holder, None);
        assert_eq!(officials[1].how, How::Vacant);
    }

    #[test]
    fn a_named_write_in_winner_keeps_the_name() {
        let elections = vec![election(
            "2026-03-10",
            vec![race(
                "Ward 2 Councilor",
                1,
                "2 year term",
                &[("Write-in: Cy Placeholder", [NONE, Some(9), NONE])],
            )],
        )];

        let officials = build(&elections, &Overrides::default(), day("2026-12-07"))
            .0
            .officials;

        assert_eq!(officials[0].holder.as_deref(), Some("Cy Placeholder"));
    }

    fn overrides(json: &str) -> Overrides {
        serde_json::from_str(json).unwrap()
    }

    fn council_of_two() -> Vec<Election> {
        vec![election(
            "2026-03-10",
            vec![
                race(
                    "Ward 1 Councilor",
                    1,
                    "2 year term",
                    &[("Ada Example", [Some(9), NONE, NONE])],
                ),
                race(
                    "Ward 2 Councilor",
                    1,
                    "2 year term",
                    &[("Bo Sample", [NONE, Some(9), NONE])],
                ),
            ],
        )]
    }

    #[test]
    fn a_role_goes_to_the_matching_holder_even_with_a_middle_initial() {
        let o = overrides(
            r#"{"roles":[{"body":"City Council","holder":"Ada Q. Example","role":"Mayor"}]}"#,
        );

        let officials = build(&council_of_two(), &o, day("2026-12-07")).0.officials;

        assert_eq!(officials[0].role.as_deref(), Some("Mayor"));
        assert_eq!(officials[1].role, None);
    }

    #[test]
    fn a_departure_with_no_appointment_leaves_the_seat_vacant_since_that_month() {
        let o = overrides(
            r#"{"departures":[{"body":"City Council","holder":"Bo Sample","on":"2026-10-28"}]}"#,
        );

        let officials = build(&council_of_two(), &o, day("2026-12-07")).0.officials;

        let seat = officials.iter().find(|o| o.seat == "Ward 2").unwrap();
        assert_eq!(
            (seat.how, seat.holder.clone(), seat.since.as_deref()),
            (How::Vacant, None, Some("2026-10"))
        );
        assert!(seat.race.is_none());
    }

    #[test]
    fn an_appointment_fills_the_departed_seat_and_keeps_its_term_end() {
        let o = overrides(
            r#"{"departures":[{"body":"City Council","holder":"Bo Sample","on":"2026-10-28"}],
                "appointments":[{"body":"City Council","holder":"Di Stand-in","replaces":"Bo Sample","since":"2026-11"}]}"#,
        );

        let officials = build(&council_of_two(), &o, day("2026-12-07")).0.officials;

        let seat = officials.iter().find(|o| o.seat == "Ward 2").unwrap();
        assert_eq!(seat.how, How::Appointed);
        assert_eq!(seat.holder.as_deref(), Some("Di Stand-in"));
        assert_eq!(seat.term_ends.as_deref(), Some("2028-03"));
        assert_eq!(officials.len(), 2);
    }

    #[test]
    fn an_override_that_matches_nobody_warns_and_changes_nothing() {
        let o = overrides(
            r#"{"roles":[{"body":"City Council","holder":"Zed Nobody","role":"Mayor"}],
                "departures":[{"body":"City Council","holder":"Zed Nobody","on":"2026-10-28"}]}"#,
        );

        let (block, warnings) = build(&council_of_two(), &o, day("2026-12-07"));

        assert_eq!(warnings.len(), 2);
        assert!(
            block
                .officials
                .iter()
                .all(|o| o.how == How::Elected && o.role.is_none())
        );
    }

    #[test]
    fn the_checked_in_overrides_parse() {
        checked_in_overrides().unwrap();
    }

    #[test]
    fn the_block_writes_the_shape_the_page_reads() {
        let (block, _) = build(&council_of_two(), &Overrides::default(), day("2026-12-07"));

        let json = serde_json::to_value(&block).unwrap();

        let first = &json["officials"][0];
        assert_eq!(first["body"], "City Council");
        assert_eq!(first["how"], "elected");
        assert!(first["role"].is_null());
        assert!(first.get("since").is_none());
        assert!(first["race"].get("position").is_none());
        assert_eq!(json["as_of"], "2026-12-07");
    }
}
