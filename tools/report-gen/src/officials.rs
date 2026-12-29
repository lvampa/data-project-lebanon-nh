//! The `officials` block of `elections.json`: who holds each elected seat, from the winners of
//! the city's races.
//!
//! The sheets say who won. They do not say who is the mayor, who resigned, or who was
//! appointed, so the block has no roles, appointments or vacancies. The page's roster and a file of
//! overrides for those are deferred.

use chrono::{DateTime, Datelike, Duration, NaiveDate, Utc, Weekday};
use serde::Serialize;

use crate::elections::{Election, Race};

const WRITE_IN: &str = "Write-in";
const WORDS: [(&str, i32); 3] = [("one", 1), ("two", 2), ("three", 3)];

#[derive(Debug, Serialize, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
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
    WriteIn,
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
    /// YYYY-MM.
    pub term_ends: Option<String>,
    pub how: How,
    pub race: Option<RaceLink>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct OfficialsBlock {
    pub as_of: String,
    pub officials: Vec<Official>,
    /// How many people each listed seat holds, for `check-export` to compare the list with.
    /// The page does not read it.
    pub seat_sizes: Vec<SeatSize>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct SeatSize {
    pub body: Body,
    pub seat: String,
    pub size: usize,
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
    if compact.starts_with("schoolboard") {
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

/// How many people hold a seat at once, as the clerk's results show it: a ward has two council
/// seats, three councilors serve at large, and a ward has one moderator, one clerk and three
/// supervisors of the checklist. The School Board's 9 and the Library trustees' 7 are observed
/// from the results, not taken from the charter or the library's page.
pub fn office_size(body: Body, seat: &str) -> usize {
    match body {
        Body::CityCouncil if seat == "At-large" => 3,
        Body::CityCouncil => 2,
        Body::SchoolBoard => 9,
        Body::Library => 7,
        Body::WardOfficers if seat.ends_with("Supervisor of the Checklist") => 3,
        Body::WardOfficers => 1,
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

/// A term ends at the city election in its last month, the second Tuesday of March. The seat
/// is kept through election day, since the results are not in the database yet.
fn term_has_ended(term_ends: &str, as_of: NaiveDate) -> bool {
    let (Some(year), Some(month)) = (
        term_ends.get(..4).and_then(|y| y.parse::<i32>().ok()),
        term_ends.get(5..7).and_then(|m| m.parse::<u32>().ok()),
    ) else {
        return true;
    };
    NaiveDate::from_weekday_of_month_opt(year, month, Weekday::Tue, 2)
        .is_none_or(|election_day| as_of > election_day)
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
    let seats = seats_of(race);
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

pub fn build(elections: &[Election], as_of: NaiveDate) -> OfficialsBlock {
    let mut officials = elected_officials(elections, as_of);
    officials.sort_by(|a, b| {
        (a.body, seat_order(&a.seat), &a.seat, &a.holder).cmp(&(
            b.body,
            seat_order(&b.seat),
            &b.seat,
            &b.holder,
        ))
    });
    let mut seat_sizes: Vec<SeatSize> = Vec::new();
    for official in &officials {
        let known = seat_sizes
            .iter()
            .any(|s| s.body == official.body && s.seat == official.seat);
        if !known {
            seat_sizes.push(SeatSize {
                body: official.body,
                seat: official.seat.clone(),
                size: office_size(official.body, &official.seat),
            });
        }
    }
    OfficialsBlock {
        as_of: as_of.to_string(),
        officials,
        seat_sizes,
    }
}

fn seat_order(seat: &str) -> u8 {
    if seat == "At-large" { 9 } else { 0 }
}

/// The seats a race fills. A "(0)" cell on a sheet still means a seat was on the ballot.
fn seats_of(race: &Race) -> usize {
    usize::try_from(race.seats).unwrap_or(1).max(1)
}

/// The officials one race gives, and what is needed to tell whether a newer race replaces them.
#[derive(Clone)]
struct RaceOfficials {
    body: Body,
    seat: String,
    term_ends: String,
    date: NaiveDate,
    seats: usize,
    officials: Vec<Official>,
}

fn elected_officials(elections: &[Election], as_of: NaiveDate) -> Vec<Official> {
    let races = current_races(elections, as_of);
    let mut keys: Vec<(Body, String)> = Vec::new();
    for race in &races {
        if !keys.iter().any(|(b, s)| *b == race.body && *s == race.seat) {
            keys.push((race.body, race.seat.clone()));
        }
    }
    keys.into_iter()
        .flat_map(|(body, seat)| {
            let group: Vec<RaceOfficials> = races
                .iter()
                .filter(|r| r.body == body && r.seat == seat)
                .cloned()
                .collect();
            settle(group, office_size(body, &seat))
        })
        .collect()
}

/// The holders of one seat, from every current race for it.
///
/// - A one-seat office (a moderator, a ward clerk) has the winner of the newest election,
///   whatever the term end: the 2025 and 2026 Ward 2 moderator races both ending in 2027, or a
///   2026 full term ending in 2028, leave one holder.
/// - Otherwise a newer race for the same term end replaces an older one that filled no more
///   seats. Seats that end in different years, such as ward councilors elected in alternate
///   years, all stay.
/// - If that still leaves more holders than the office has, a newer race with fewer seats
///   replaces the older races' unnamed write-in holders first.
/// - If it is still over, every winner is shown, and the newer ones say so: the sheet does not
///   say whose seat a race refilled.
fn settle(mut group: Vec<RaceOfficials>, size: usize) -> Vec<Official> {
    group.sort_by_key(|race| race.date);
    if size == 1 {
        let newest = group.last().map(|race| race.date);
        group.retain(|race| Some(race.date) == newest);
    } else {
        let all = group.clone();
        group.retain(|race| {
            !all.iter().any(|other| {
                other.term_ends == race.term_ends
                    && other.date > race.date
                    && other.seats >= race.seats
            })
        });
    }
    let holders = |group: &[RaceOfficials]| group.iter().map(|r| r.officials.len()).sum::<usize>();
    for newer in 1..group.len() {
        let mut to_replace = group[newer].officials.len();
        for older in 0..newer {
            while to_replace > 0 && holders(&group) > size {
                let Some(at) = group[older]
                    .officials
                    .iter()
                    .position(|o| o.how == How::WriteIn)
                else {
                    break;
                };
                group[older].officials.remove(at);
                to_replace -= 1;
            }
        }
    }
    if holders(&group) > size {
        let oldest = group[0].date;
        for race in group.iter_mut().filter(|race| race.date > oldest) {
            let refilled = if race.seats == 1 {
                "one seat".to_string()
            } else {
                format!("{} seats", race.seats)
            };
            let note = format!(
                "Elected in {} to refill {refilled}. The clerk's results don't say whose.",
                race.date.year()
            );
            for official in &mut race.officials {
                official.note = Some(note.clone());
            }
        }
    }
    group.into_iter().flat_map(|r| r.officials).collect()
}

fn current_races(elections: &[Election], as_of: NaiveDate) -> Vec<RaceOfficials> {
    let mut found = Vec::new();
    // Only a city election's sheets count the whole vote for a seat. A state election's are
    // Lebanon's share of a wider race.
    for election in elections.iter().filter(|e| e.kind == "city") {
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
            let summary = summarize_race(race);
            let link = RaceLink {
                date: election.date.clone(),
                office: race.office.clone(),
                margin: summary.margin,
                uncontested: summary.uncontested,
                position: (position > 1).then_some(position),
            };
            let official = |holder: Option<String>, how: How| Official {
                body,
                seat: seat.clone(),
                holder,
                term_ends: Some(term_ends.clone()),
                how,
                race: Some(link.clone()),
                note: None,
            };
            let seats = seats_of(race);
            let winners: Vec<&CandidateRow> = summary.ordered.iter().filter(|c| c.won).collect();
            let mut officials: Vec<Official> = winners
                .iter()
                .map(|w| official(Some(holder_name(&w.name)), How::Elected))
                .collect();
            // A seat no named candidate won, with write-in votes cast, went to a write-in whose
            // name the clerk does not publish. A seat with none is not listed: the sheet cannot
            // say it is vacant.
            let tied = summary.ordered.iter().filter(|c| !c.write_in).count() > seats;
            if summary.write_in_votes > 0 && !tied {
                officials.extend((winners.len()..seats).map(|_| official(None, How::WriteIn)));
            }
            found.push(RaceOfficials {
                body,
                seat: seat.clone(),
                term_ends: term_ends.clone(),
                date,
                seats,
                officials,
            });
        }
    }
    found
}

/// Today's date in New York, where the city is. The United States changes its clocks on the
/// second Sunday of March and the first Sunday of November, at 2am local time.
pub fn today_in_new_york(now: DateTime<Utc>) -> NaiveDate {
    let year = now.year();
    let change = |month: u32, nth: u8, hour: u32| {
        NaiveDate::from_weekday_of_month_opt(year, month, Weekday::Sun, nth)
            .and_then(|day| day.and_hms_opt(hour, 0, 0))
            .map(|at| at.and_utc())
    };
    // 2am EST is 07:00 UTC, and 2am EDT is 06:00 UTC.
    let summer = match (change(3, 2, 7), change(11, 1, 6)) {
        (Some(start), Some(end)) => now >= start && now < end,
        _ => false,
    };
    let offset = if summer { 4 } else { 5 };
    (now - Duration::hours(offset)).date_naive()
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
            ballot: None,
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
    fn a_state_election_seats_no_one() {
        let general = Election {
            kind: "general".to_string(),
            ..election(
                "2026-11-03",
                vec![named_race(
                    "Ward 1 Councilor",
                    1,
                    "2 year term",
                    &["Candidate A"],
                )],
            )
        };

        let block = build(&[general], day("2026-12-01"));

        assert_eq!(block.officials.len(), 0);
    }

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

        let block = build(&elections, day("2026-12-07"));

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
    fn a_term_that_ended_is_not_listed_and_one_ending_this_march_is_kept_through_election_day() {
        let elections = vec![election(
            "2025-03-11",
            vec![race(
                "Ward 1 Councilor",
                1,
                "2 year term",
                &[("Ada Example", [Some(10), NONE, NONE])],
            )],
        )];

        let before = build(&elections, day("2027-03-01"));
        let after = build(&elections, day("2027-03-10"));

        assert_eq!(before.officials.len(), 1);
        assert_eq!(after.officials, []);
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

        assert_eq!(build(&elections, day("2026-12-07")).officials, []);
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

        let officials = build(&elections, day("2026-12-07")).officials;

        let positions: Vec<(Option<&str>, Option<usize>)> = officials
            .iter()
            .map(|o| (o.holder.as_deref(), o.race.as_ref().unwrap().position))
            .collect();
        assert!(positions.contains(&(Some("Ada Example"), None)));
        assert!(positions.contains(&(Some("Bo Sample"), Some(2))));
    }

    #[test]
    fn a_seat_with_no_named_winner_is_write_in_and_a_seat_with_no_votes_is_not_listed() {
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

        let officials = build(&elections, day("2026-12-07")).officials;

        assert_eq!(officials[0].how, How::WriteIn);
        assert_eq!(officials[0].holder, None);
        assert_eq!(officials.len(), 1);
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

        let officials = build(&elections, day("2026-12-07")).officials;

        assert_eq!(officials[0].holder.as_deref(), Some("Cy Placeholder"));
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
    fn the_block_writes_the_shape_the_page_reads() {
        let block = build(&council_of_two(), day("2026-12-07"));

        let json = serde_json::to_value(&block).unwrap();

        let first = &json["officials"][0];
        assert_eq!(first["body"], "City Council");
        assert_eq!(first["how"], "elected");
        assert!(first["race"].get("position").is_none());
        assert_eq!(json["as_of"], "2026-12-07");
    }

    #[test]
    fn every_official_has_only_the_keys_and_values_the_page_schema_accepts() {
        let mut elections = council_of_two();
        elections[0].races.push(race(
            "Ward 3 Moderator",
            1,
            "2 year term",
            &[("Write-in", [NONE, NONE, Some(4)])],
        ));
        let block = build(&elections, day("2026-12-07"));

        let json = serde_json::to_value(&block).unwrap();

        // officialSchema in frontend/shared/lib/schemas.ts: how is elected or write-in, role
        // since and note are left out, and the rest is always present.
        let allowed_how = ["elected", "write-in"];
        let allowed_bodies = [
            "City Council",
            "School Board",
            "Library Board of Trustees",
            "Ward officers",
        ];
        for official in json["officials"].as_array().unwrap() {
            let keys: Vec<&str> = official
                .as_object()
                .unwrap()
                .keys()
                .map(String::as_str)
                .collect();
            for key in ["body", "seat", "holder", "term_ends", "how", "race"] {
                assert!(keys.contains(&key), "{key} is missing");
            }
            for key in ["role", "since", "note"] {
                assert!(!keys.contains(&key), "{key} must be left out");
            }
            assert!(allowed_how.contains(&official["how"].as_str().unwrap()));
            assert!(allowed_bodies.contains(&official["body"].as_str().unwrap()));
        }
        assert!(
            json["officials"]
                .as_array()
                .unwrap()
                .iter()
                .any(|o| o["how"] == "write-in" && o["holder"].is_null())
        );
    }

    #[test]
    fn a_newer_race_for_the_same_seat_and_term_end_replaces_the_older_one() {
        // The 2025 race is two years and the 2026 one is one year, and both end in March 2027.
        let elections = vec![
            election(
                "2025-03-11",
                vec![race(
                    "Ward 2 Moderator",
                    1,
                    "2 year term",
                    &[("Old Holder", [NONE, Some(9), NONE])],
                )],
            ),
            election(
                "2026-03-10",
                vec![race(
                    "Ward 2 Ward Moderator",
                    1,
                    "1 year term",
                    &[("New Holder", [NONE, Some(9), NONE])],
                )],
            ),
        ];

        let officials = build(&elections, day("2026-12-07")).officials;

        let holders: Vec<_> = officials.iter().map(|o| o.holder.as_deref()).collect();
        assert_eq!(holders, [Some("New Holder")]);
    }

    #[test]
    fn staggered_seats_of_one_office_with_different_term_ends_both_stay() {
        let elections = vec![
            election(
                "2025-03-11",
                vec![race(
                    "Councilors At-Large",
                    2,
                    "2 year term",
                    &[
                        ("First A", [Some(9), NONE, NONE]),
                        ("First B", [Some(8), NONE, NONE]),
                    ],
                )],
            ),
            election(
                "2026-03-10",
                vec![race(
                    "Councilors At-Large",
                    1,
                    "2 year term",
                    &[("Second A", [Some(9), NONE, NONE])],
                )],
            ),
        ];

        let officials = build(&elections, day("2026-12-07")).officials;

        assert_eq!(officials.len(), 3);
    }

    #[test]
    fn a_newer_race_with_fewer_seats_does_not_replace_a_full_board() {
        // Three trustees through 2028, then one vacancy filled to the same month.
        let elections = vec![
            election(
                "2025-03-11",
                vec![race(
                    "Library Board of Trustees",
                    3,
                    "3 year term",
                    &[
                        ("A", [Some(9), NONE, NONE]),
                        ("B", [Some(8), NONE, NONE]),
                        ("C", [Some(7), NONE, NONE]),
                    ],
                )],
            ),
            election(
                "2026-03-10",
                vec![race(
                    "Library Board of Trustees",
                    1,
                    "2 year term",
                    &[("D", [Some(9), NONE, NONE])],
                )],
            ),
        ];

        let officials = build(&elections, day("2026-12-07")).officials;

        assert_eq!(officials.len(), 4);
    }

    #[test]
    fn two_races_of_one_office_in_the_same_election_both_stay() {
        let council = |name: &str| {
            race(
                "Ward 1 Councilor",
                1,
                "2 year term",
                &[(name, [Some(10), NONE, NONE])],
            )
        };
        let elections = vec![election("2026-03-10", vec![council("A"), council("B")])];

        assert_eq!(build(&elections, day("2026-12-07")).officials.len(), 2);
    }

    #[test]
    fn a_zero_seat_cell_counts_as_one_seat() {
        let r = race(
            "Ward 1 Moderator",
            0,
            "2 year term",
            &[("A", [Some(5), NONE, NONE]), ("B", [Some(4), NONE, NONE])],
        );

        let summary = summarize_race(&r);

        assert_eq!(summary.margin, Some(1));
    }

    #[test]
    fn the_date_in_new_york_follows_daylight_time() {
        let at = |text: &str| today_in_new_york(text.parse::<DateTime<Utc>>().unwrap());

        // 03:00 UTC on 10 March 2026 is 11pm the evening before in EDT, which began on the 8th.
        assert_eq!(at("2026-03-10T03:00:00Z"), day("2026-03-09"));
        // The same hour in January is 10pm EST the evening before.
        assert_eq!(at("2026-01-10T03:00:00Z"), day("2026-01-09"));
        // 04:30 UTC in summer is 12:30am EDT, the same day.
        assert_eq!(at("2026-07-10T04:30:00Z"), day("2026-07-10"));
        // The same time in winter is still the evening before.
        assert_eq!(at("2026-12-10T04:30:00Z"), day("2026-12-09"));
    }

    fn named_race(office: &str, seats: i32, term: &str, names: &[&str]) -> Race {
        let candidates: Vec<(&str, [Option<i32>; 3])> = names
            .iter()
            .enumerate()
            .map(|(n, name)| (*name, [Some(100 - i32::try_from(n).unwrap()), NONE, NONE]))
            .collect();
        race(office, seats, term, &candidates)
    }

    fn holders_of(block: &OfficialsBlock, seat: &str) -> Vec<Option<String>> {
        block
            .officials
            .iter()
            .filter(|o| o.seat == seat)
            .map(|o| o.holder.clone())
            .collect()
    }

    #[test]
    fn a_one_seat_office_has_the_newest_winner_whatever_the_term_end() {
        // 2025 ends in 2027 and a 2026 full term ends in 2028.
        let elections = vec![
            election(
                "2025-03-11",
                vec![named_race("Ward 1 Ward Clerk", 1, "2 year term", &["Old"])],
            ),
            election(
                "2026-03-10",
                vec![named_race("Ward 1 Ward Clerk", 1, "2 year term", &["New"])],
            ),
        ];

        let block = build(&elections, day("2026-12-07"));

        assert_eq!(
            holders_of(&block, "Ward 1 Clerk"),
            [Some("New".to_string())]
        );
    }

    #[test]
    fn a_newer_race_with_fewer_seats_replaces_the_older_write_ins_first() {
        // Ward 2 supervisors: one named and two write-ins in 2025, two more write-ins in 2026,
        // both ending in March 2027. The checklist has three seats.
        let elections = vec![
            election(
                "2025-03-11",
                vec![race(
                    "Ward 2 Sup. Of Checklist",
                    3,
                    "2 year term",
                    &[
                        ("Named", [NONE, Some(9), NONE]),
                        ("Write-in", [NONE, Some(4), NONE]),
                    ],
                )],
            ),
            election(
                "2026-03-10",
                vec![race(
                    "Ward 2 Sup. Of Checklist",
                    2,
                    "1 year term",
                    &[("Write-in", [NONE, Some(3), NONE])],
                )],
            ),
        ];

        let block = build(&elections, day("2026-12-07"));

        let seat = "Ward 2 Supervisor of the Checklist";
        let holders = holders_of(&block, seat);
        assert_eq!(holders.len(), 3);
        assert_eq!(
            holders
                .iter()
                .filter(|h| h.as_deref() == Some("Named"))
                .count(),
            1
        );
        let write_ins: Vec<&Official> = block
            .officials
            .iter()
            .filter(|o| o.how == How::WriteIn)
            .collect();
        assert_eq!(write_ins.len(), 2);
        // Both are the 2026 write-ins, and nothing says the seat is over.
        assert!(
            write_ins
                .iter()
                .all(|o| o.race.as_ref().unwrap().date == "2026-03-10")
        );
        assert!(block.officials.iter().all(|o| o.note.is_none()));
    }

    #[test]
    fn a_group_still_over_its_size_shows_everyone_and_notes_the_newer_winner() {
        // Ward 3 supervisors: three named in 2025 and one in 2026, with no write-ins to replace.
        let elections = vec![
            election(
                "2025-03-11",
                vec![named_race(
                    "Ward 3 Sup. Of Checklist",
                    3,
                    "2 year term",
                    &["A", "B", "C"],
                )],
            ),
            election(
                "2026-03-10",
                vec![named_race(
                    "Ward 3 Sup. Of Checklist",
                    1,
                    "1 year term",
                    &["D"],
                )],
            ),
        ];

        let block = build(&elections, day("2026-12-07"));

        let seat = "Ward 3 Supervisor of the Checklist";
        assert_eq!(holders_of(&block, seat).len(), 4);
        let noted: Vec<&Official> = block
            .officials
            .iter()
            .filter(|o| o.note.is_some())
            .collect();
        assert_eq!(noted.len(), 1);
        assert_eq!(noted[0].holder.as_deref(), Some("D"));
        assert_eq!(
            noted[0].note.as_deref(),
            Some("Elected in 2026 to refill one seat. The clerk's results don't say whose.")
        );
    }

    #[test]
    fn the_note_counts_the_seats_when_a_newer_race_has_several() {
        let elections = vec![
            election(
                "2025-03-11",
                vec![named_race(
                    "Ward 3 Sup. Of Checklist",
                    3,
                    "2 year term",
                    &["A", "B", "C"],
                )],
            ),
            election(
                "2026-03-10",
                vec![named_race(
                    "Ward 3 Sup. Of Checklist",
                    2,
                    "1 year term",
                    &["D", "E"],
                )],
            ),
        ];

        let block = build(&elections, day("2026-12-07"));

        let note = block.officials.iter().find_map(|o| o.note.clone()).unwrap();
        assert!(note.contains("refill 2 seats"));
    }

    #[test]
    fn a_full_board_is_not_noted_and_the_sizes_are_written() {
        let block = build(&council_of_two(), day("2026-12-07"));

        assert!(block.officials.iter().all(|o| o.note.is_none()));
        let sizes: Vec<(String, usize)> = block
            .seat_sizes
            .iter()
            .map(|s| (s.seat.clone(), s.size))
            .collect();
        assert_eq!(
            sizes,
            [("Ward 1".to_string(), 2), ("Ward 2".to_string(), 2)]
        );
    }

    #[test]
    fn office_sizes_follow_the_office_table() {
        assert_eq!(office_size(Body::WardOfficers, "Ward 2 Moderator"), 1);
        assert_eq!(office_size(Body::WardOfficers, "Ward 2 Clerk"), 1);
        assert_eq!(
            office_size(Body::WardOfficers, "Ward 2 Supervisor of the Checklist"),
            3
        );
        assert_eq!(office_size(Body::CityCouncil, "At-large"), 3);
        assert_eq!(office_size(Body::CityCouncil, "Ward 3"), 2);
    }
}
