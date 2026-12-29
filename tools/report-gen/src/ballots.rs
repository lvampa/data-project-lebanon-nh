//! Matches the questions read from the sample ballots to the questions on the results sheets.
//!
//! The sheets have the votes and the ballots have the wording, and nothing joins them but the
//! election's year, the body (city or school) and the question's place. A question is matched
//! by number when the sheet's heading has one ("ARTICLE 2") and the ballot's wording starts
//! with the same words, and by order among those left when both sides have the same count and
//! the heading's words are in the wording.
//! Anything else stays unmatched and publishes with no wording. It is never guessed.

use anyhow::Result;

use crate::elections::{BallotSource, Cost, Election, Question, Recommendation};

/// A ballot's title text is checked against this many characters for the heading's words.
const HEADING_CHARACTERS: usize = 120;
/// Words the clerk's headings carry that the ballot's wording does not need to repeat:
/// "Ballot Question: KENO" is about Keno.
const FILLER_WORDS: [&str; 2] = ["ballot", "question"];

#[derive(Debug, sqlx::FromRow, Clone)]
pub struct BallotRow {
    pub document_id: i32,
    pub election_year: i32,
    pub body: String,
    pub source_url: String,
    pub number: Option<i32>,
    pub text: String,
    pub page: Option<i32>,
    pub ai_summary: String,
    pub threshold: Option<f64>,
    pub effective: Option<String>,
    pub cost_amount: Option<i32>,
    pub cost_funding: Option<String>,
    pub cost_from_taxes: Option<bool>,
    pub recommendations: Option<String>,
}

pub fn attach(elections: &mut [Election], ballots: &[BallotRow]) -> Result<()> {
    // The ballot is for the year's first city election, so a special election later in the same
    // year does not take the March ballot's wording.
    let mut attached_years: Vec<i32> = Vec::new();
    for election in elections.iter_mut().filter(|e| e.kind == "city") {
        let Some(year) = election.date.get(..4).and_then(|y| y.parse::<i32>().ok()) else {
            continue;
        };
        if attached_years.contains(&year) {
            continue;
        }
        attached_years.push(year);
        for body in ["city", "school"] {
            let candidates: Vec<&BallotRow> = ballots
                .iter()
                .filter(|b| b.election_year == year && b.body == body)
                .collect();
            // Two ballots for one year and body cannot be told apart by order.
            if candidates
                .iter()
                .any(|b| b.document_id != candidates[0].document_id)
            {
                continue;
            }
            let at: Vec<usize> = election
                .questions
                .iter()
                .enumerate()
                .filter(|(_, q)| q.body == body)
                .map(|(i, _)| i)
                .collect();
            let pairs = match_questions(
                &at.iter()
                    .map(|i| election.questions[*i].name.as_str())
                    .collect::<Vec<_>>(),
                &candidates,
            );
            for (sheet_at, ballot) in pairs {
                fill(&mut election.questions[at[sheet_at]], candidates[ballot])?;
            }
        }
    }
    Ok(())
}

/// Pairs of (index among the sheet's questions, index among the ballot's).
fn match_questions(names: &[&str], ballots: &[&BallotRow]) -> Vec<(usize, usize)> {
    let mut taken = vec![false; ballots.len()];
    let mut matched: Vec<Option<usize>> = vec![None; names.len()];
    for (at, name) in names.iter().enumerate() {
        let Some(number) = trailing_number(name) else {
            continue;
        };
        let found = ballots.iter().enumerate().position(|(i, b)| {
            !taken[i] && b.number == Some(number) && heading_words_match(name, &b.text)
        });
        if let Some(i) = found {
            taken[i] = true;
            matched[at] = Some(i);
        }
    }
    // A heading with words of its own, such as "Ballot Question: KENO", matches the one ballot
    // question that has them, whatever the order or count.
    for (at, name) in names.iter().enumerate() {
        if matched[at].is_some() || heading_words(name).is_empty() {
            continue;
        }
        let mut found = (0..ballots.len())
            .filter(|i| !taken[*i] && heading_words_match(name, &ballots[*i].text));
        if let (Some(i), None) = (found.next(), found.next()) {
            taken[i] = true;
            matched[at] = Some(i);
        }
    }
    let loose_sheet: Vec<usize> = (0..names.len()).filter(|i| matched[*i].is_none()).collect();
    let loose_ballot: Vec<usize> = (0..ballots.len()).filter(|i| !taken[*i]).collect();
    if loose_sheet.len() == loose_ballot.len() {
        for (at, i) in loose_sheet.into_iter().zip(loose_ballot) {
            // The order only pairs them when the heading's words are in the wording too, so
            // a reordered ballot leaves its questions unmatched, not mismatched.
            if heading_words_match(names[at], &ballots[i].text) {
                matched[at] = Some(i);
            }
        }
    }
    matched
        .into_iter()
        .enumerate()
        .filter_map(|(at, ballot)| Some((at, ballot?)))
        .collect()
}

/// The number at the end of a heading: "ARTICLE 2" is 2, "Zoning Amendment #1" is 1.
fn trailing_number(name: &str) -> Option<i32> {
    let digits: String = name
        .chars()
        .rev()
        .skip_while(|c| !c.is_ascii_digit())
        .take_while(char::is_ascii_digit)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .collect();
    digits.parse().ok()
}

/// The words of a heading that say what it is about, in lower case.
fn heading_words(name: &str) -> Vec<String> {
    name.to_lowercase()
        .split(|c: char| !c.is_alphabetic())
        .filter(|w| !w.is_empty() && !FILLER_WORDS.contains(w))
        .map(str::to_string)
        .collect()
}

/// Every word of the sheet's heading is in the start of the ballot's wording.
fn heading_words_match(name: &str, text: &str) -> bool {
    let start: String = text
        .chars()
        .take(HEADING_CHARACTERS)
        .collect::<String>()
        .to_lowercase();
    heading_words(name).iter().all(|word| start.contains(word))
}

fn fill(question: &mut Question, ballot: &BallotRow) -> Result<()> {
    question.text = Some(ballot.text.clone());
    question.ai_summary = Some(ballot.ai_summary.clone());
    question.effective.clone_from(&ballot.effective);
    if let Some(threshold) = ballot.threshold {
        question.threshold = Some(threshold);
        question.threshold_source = Some("ballot");
    }
    question.cost = match (
        &ballot.cost_amount,
        &ballot.cost_funding,
        ballot.cost_from_taxes,
    ) {
        (Some(amount), Some(funding), Some(from_taxes)) => Some(Cost {
            amount: *amount,
            funding: funding.clone(),
            from_taxes,
        }),
        _ => None,
    };
    // Rows stored before the model kept None as SQL NULL hold a JSON null instead.
    question.recommendations = match &ballot.recommendations {
        Some(json) => {
            serde_json::from_str::<Option<Vec<Recommendation>>>(json)?.unwrap_or_default()
        }
        None => Vec::new(),
    };
    question.source = Some(BallotSource {
        url: ballot.source_url.clone(),
        page: ballot.page,
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ballot(number: Option<i32>, text: &str) -> BallotRow {
        BallotRow {
            document_id: 1,
            election_year: 2026,
            body: "school".to_string(),
            source_url: "https://www.lebanonnh.gov/DocumentCenter/View/1".to_string(),
            number,
            text: text.to_string(),
            page: Some(1),
            ai_summary: "One. Two.".to_string(),
            threshold: Some(0.5),
            effective: None,
            cost_amount: Some(400_000),
            cost_funding: Some("From the fund balance".to_string()),
            cost_from_taxes: Some(false),
            recommendations: Some(r#"[{"by":"School Board","yes":9,"no":0}]"#.to_string()),
        }
    }

    fn question(name: &str, body: &'static str) -> Question {
        Question {
            name: name.to_string(),
            text: None,
            threshold: None,
            threshold_source: None,
            yes: [Some(1), Some(1), Some(1)],
            no: [Some(0), Some(0), Some(0)],
            body,
            ai_summary: None,
            effective: None,
            cost: None,
            recommendations: Vec::new(),
            source: None,
        }
    }

    fn city_election(questions: Vec<Question>) -> Election {
        Election {
            date: "2026-03-10".to_string(),
            kind: "city".to_string(),
            preliminary: false,
            note: None,
            wards: None,
            missing: Some("x".to_string()),
            races: vec![],
            questions,
            sources: vec![],
        }
    }

    #[test]
    fn a_numbered_article_matches_by_number_even_when_the_ballot_skips_one() {
        let mut elections = vec![city_election(vec![
            question("ARTICLE 2", "school"),
            question("ARTICLE 3", "school"),
        ])];
        // Article 1 elects officials and is not a question, so the ballot list starts at 2.
        let ballots = vec![
            ballot(Some(2), "Article 02 Operating Budget"),
            ballot(Some(3), "Article 03 Bargaining Agreement"),
        ];

        attach(&mut elections, &ballots).unwrap();

        let questions = &elections[0].questions;
        assert!(questions[0].text.as_deref().unwrap().contains("Operating"));
        assert!(questions[1].text.as_deref().unwrap().contains("Bargaining"));
    }

    #[test]
    fn a_matched_question_takes_the_ballot_fields_and_its_source() {
        let mut elections = vec![city_election(vec![question("ARTICLE 2", "school")])];

        attach(&mut elections, &[ballot(Some(2), "Article 02 Budget")]).unwrap();

        let q = &elections[0].questions[0];
        assert_eq!(q.threshold, Some(0.5));
        assert_eq!(q.threshold_source, Some("ballot"));
        assert_eq!(q.cost.as_ref().unwrap().amount, 400_000);
        assert_eq!(q.recommendations[0].yes, 9);
        assert_eq!(q.source.as_ref().unwrap().page, Some(1));
        assert_eq!(q.ai_summary.as_deref(), Some("One. Two."));
    }

    #[test]
    fn a_stored_json_null_means_no_recommendations() {
        let mut elections = vec![city_election(vec![question("ARTICLE 2", "school")])];
        let mut row = ballot(Some(2), "Article 02 Budget");
        row.recommendations = Some("null".to_string());

        attach(&mut elections, &[row]).unwrap();

        assert_eq!(elections[0].questions[0].recommendations.len(), 0);
    }

    #[test]
    fn unnumbered_questions_match_by_order_when_the_counts_agree() {
        let mut elections = vec![city_election(vec![
            question("Charter Amendment", "city"),
            question("Question 1", "city"),
        ])];
        let mut keno = ballot(None, "Question: Shall we prohibit Keno");
        keno.body = "city".to_string();
        let mut charter = ballot(None, "Proposed Charter Amendment");
        charter.body = "city".to_string();

        attach(&mut elections, &[charter, keno]).unwrap();

        let questions = &elections[0].questions;
        assert!(questions[0].text.as_deref().unwrap().contains("Charter"));
        assert!(questions[1].text.as_deref().unwrap().contains("Keno"));
    }

    #[test]
    fn two_ballots_for_one_year_and_body_match_nothing() {
        let mut elections = vec![city_election(vec![question("ARTICLE 2", "school")])];
        let first = ballot(Some(2), "Article 02 Budget");
        let second = BallotRow {
            document_id: 2,
            ..ballot(Some(2), "Article 02 Budget")
        };

        attach(&mut elections, &[first, second]).unwrap();

        assert_eq!(elections[0].questions[0].text, None);
    }

    #[test]
    fn a_reordered_ballot_matches_by_heading_not_by_position() {
        let mut elections = vec![city_election(vec![
            question("Charter Amendment", "city"),
            question("Zoning Amendment #1", "city"),
        ])];
        let mut zoning = ballot(None, "ZONING ARTICLE Amendment #1 Are you in favor");
        zoning.body = "city".to_string();
        let mut charter = ballot(None, "Proposed Charter Amendment");
        charter.body = "city".to_string();

        // The ballot lists the zoning article first, so order would pair them crosswise.
        attach(&mut elections, &[zoning, charter]).unwrap();

        let questions = &elections[0].questions;
        assert!(questions[0].text.as_deref().unwrap().contains("Charter"));
        assert!(questions[1].text.as_deref().unwrap().contains("ZONING"));
    }

    #[test]
    fn two_headings_with_the_same_words_are_paired_by_order_only_when_the_counts_agree() {
        // "Question 1" and "Question 2" say nothing of their own, so only order pairs them.
        let mut elections = vec![city_election(vec![
            question("Question 1", "city"),
            question("Question 2", "city"),
        ])];
        let city = |text: &str| BallotRow {
            body: "city".to_string(),
            ..ballot(None, text)
        };

        attach(&mut elections, &[city("Question: A"), city("Question: B")]).unwrap();
        assert!(elections[0].questions.iter().all(|q| q.text.is_some()));

        let mut one_short = vec![city_election(vec![
            question("Question 1", "city"),
            question("Question 2", "city"),
        ])];
        attach(&mut one_short, &[city("Question: A")]).unwrap();
        assert!(one_short[0].questions.iter().all(|q| q.text.is_none()));
    }

    #[test]
    fn a_question_with_no_matching_wording_stays_unmatched_not_guessed() {
        let mut elections = vec![city_election(vec![
            question("Charter Amendment", "city"),
            question("Zoning Amendment #1", "city"),
        ])];
        let mut only = ballot(None, "Proposed Charter Amendment");
        only.body = "city".to_string();

        attach(&mut elections, &[only]).unwrap();

        let questions = &elections[0].questions;
        assert!(questions[0].text.is_some());
        assert_eq!(questions[1].text, None);
    }

    #[test]
    fn a_number_that_means_something_else_does_not_match() {
        let mut elections = vec![city_election(vec![question("Zoning Amendment #1", "city")])];
        let mut keno = ballot(Some(1), "Question 1: Shall we prohibit Keno");
        keno.body = "city".to_string();
        let mut other = ballot(Some(2), "Question 2: Social districts");
        other.body = "city".to_string();

        attach(&mut elections, &[keno, other]).unwrap();

        assert_eq!(elections[0].questions[0].text, None);
    }

    #[test]
    fn a_ballot_of_another_year_or_body_is_not_used() {
        let mut elections = vec![city_election(vec![question("ARTICLE 2", "school")])];
        let mut wrong_year = ballot(Some(2), "Article 02 Budget");
        wrong_year.election_year = 2025;
        let mut wrong_body = ballot(Some(2), "Article 02 Budget");
        wrong_body.body = "city".to_string();

        attach(&mut elections, &[wrong_year, wrong_body]).unwrap();

        assert_eq!(elections[0].questions[0].text, None);
    }

    #[test]
    fn a_state_question_is_left_alone() {
        let mut elections = vec![Election {
            kind: "general".to_string(),
            ..city_election(vec![question("Question 1", "state")])
        }];

        attach(&mut elections, &[ballot(Some(1), "Question 1")]).unwrap();

        assert_eq!(elections[0].questions[0].text, None);
    }

    #[test]
    fn a_ballot_with_no_threshold_keeps_the_sheets() {
        let mut elections = vec![city_election(vec![Question {
            threshold: Some(0.6),
            threshold_source: Some("sheet"),
            ..question("ARTICLE 2", "school")
        }])];
        let mut open = ballot(Some(2), "Article 02 Budget");
        open.threshold = None;

        attach(&mut elections, &[open]).unwrap();

        assert_eq!(elections[0].questions[0].threshold, Some(0.6));
        assert_eq!(elections[0].questions[0].threshold_source, Some("sheet"));
    }

    #[test]
    fn a_ballot_with_no_figure_has_no_cost() {
        let mut elections = vec![city_election(vec![question("ARTICLE 2", "school")])];
        let mut free = ballot(Some(2), "Article 02 Budget");
        free.cost_amount = None;
        free.cost_funding = None;
        free.cost_from_taxes = None;
        free.recommendations = None;

        attach(&mut elections, &[free]).unwrap();

        assert!(elections[0].questions[0].cost.is_none());
        assert_eq!(elections[0].questions[0].recommendations, []);
    }

    #[test]
    fn the_clerks_ballot_question_headings_match_their_wording_whatever_the_count() {
        let mut elections = vec![city_election(vec![
            question("Ballot Question: KENO", "city"),
            question("Ballot Question: Social District", "city"),
        ])];
        let city = |text: &str| BallotRow {
            body: "city".to_string(),
            ..ballot(None, text)
        };
        // The ballot also has a zoning article the sheet does not list.
        let ballots = [
            city(
                "Question: Shall we prohibit the operation of Keno games within the City of Lebanon?",
            ),
            city(
                "Question: Shall we allow the operation of social districts within the City of Lebanon?",
            ),
            city("ZONING ARTICLE Concise Statements from Council, Planning Board"),
        ];

        attach(&mut elections, &ballots).unwrap();

        let questions = &elections[0].questions;
        assert!(questions[0].text.as_deref().unwrap().contains("Keno"));
        assert!(
            questions[1]
                .text
                .as_deref()
                .unwrap()
                .contains("social districts")
        );
    }

    #[test]
    fn a_heading_that_fits_two_ballot_questions_matches_neither() {
        let mut elections = vec![city_election(vec![question(
            "Ballot Question: Games",
            "city",
        )])];
        let city = |text: &str| BallotRow {
            body: "city".to_string(),
            ..ballot(None, text)
        };
        let ballots = [
            city("Question: Shall we prohibit games of chance?"),
            city("Question: Shall we allow games of skill?"),
            city("Question: Shall we change something else?"),
        ];

        attach(&mut elections, &ballots).unwrap();

        assert_eq!(elections[0].questions[0].text, None);
    }

    #[test]
    fn a_special_election_in_the_same_year_does_not_take_the_marchs_ballot() {
        let march = city_election(vec![question("ARTICLE 2", "school")]);
        let special = Election {
            date: "2026-09-08".to_string(),
            ..city_election(vec![question("ARTICLE 2", "school")])
        };
        let mut elections = vec![march, special];

        attach(&mut elections, &[ballot(Some(2), "Article 02 Budget")]).unwrap();

        assert!(elections[0].questions[0].text.is_some());
        assert_eq!(elections[1].questions[0].text, None);
    }
}
