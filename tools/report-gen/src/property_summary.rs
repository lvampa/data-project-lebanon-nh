//! `properties/summary.json`: the town-wide figures, in the shape of `propertiesSummarySchema`.
//! Every figure is worked out from the rows `properties::fetch` reads, so the pure functions
//! here can be tested without a database. How each is counted is in
//! `docs/specs/property-records/design.md`.

use anyhow::{Result, bail};
use chrono::{Datelike, NaiveDate};
use regex::Regex;
use serde::Serialize;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::LazyLock;

use crate::properties::{ParcelRow, PriceIndexRow, PropertyData, SaleRow, TaxRateRow, ValueRow};

/// The year the assessor last revalued every property. It comes from the assessor, who does
/// it about every five years, so it changes by hand when the next revaluation is done.
const REVALUATION_YEAR: i32 = 2025;

/// A deed under this is a transfer with no sale price, as the parcel page treats it.
const MARKET_SALE_FLOOR: i32 = 100;
const BAND_WIDTH: i64 = 10;
/// The last band holds every ratio from here up.
const BAND_CEILING: i64 = 200;
const LARGEST_OWNERS: usize = 10;
const MANY_PARCELS: usize = 5;
const SINGLE_FAMILY: &str = "Single-family";
const MULTI_FAMILY: &str = "Multi-family";
const CONDO: &str = "Condominium";
const COMMERCIAL: &str = "Commercial and industrial";
const VACANT: &str = "Vacant land";
const OTHER: &str = "Other";

#[derive(Debug, PartialEq, Serialize)]
pub struct MedianHome {
    pub value: i64,
    pub previous_value: Option<i64>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Band {
    pub low: i64,
    pub high: i64,
    pub count: usize,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Fairness {
    pub median_ratio: f64,
    pub sales: usize,
    pub period: String,
    pub bands: Vec<Band>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct YearlySales {
    pub year: i32,
    pub median: i64,
    pub count: usize,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct SalesByKind {
    pub single_family: Vec<YearlySales>,
    pub condo: Vec<YearlySales>,
    pub all: Vec<YearlySales>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum OwnerKind {
    Company,
    Institution,
    Government,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct OwnerRow {
    pub name: String,
    pub parcels: usize,
    pub kind: OwnerKind,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Mailing {
    pub in_town: usize,
    pub elsewhere: usize,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Owners {
    pub company_share: f64,
    pub multi_family_company_share: Option<f64>,
    #[serde(rename = "owners_with_5_plus")]
    pub with_5_plus: usize,
    pub mailing: Mailing,
    pub largest: Vec<OwnerRow>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct LandUseGroup {
    pub group: String,
    pub parcels: usize,
    /// Assessed dollars.
    pub value: i64,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct YearIndex {
    pub year: i32,
    pub index: f64,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct PriceSeries {
    pub id: String,
    pub name: String,
    pub years: Vec<YearIndex>,
}

#[derive(Debug, Serialize)]
pub struct Summary {
    pub read_on: NaiveDate,
    pub assessment_year: i32,
    pub revaluation_year: i32,
    pub median_home: MedianHome,
    /// Oldest first.
    pub tax_rates: Vec<TaxRateRow>,
    pub fairness: Fairness,
    pub sales: SalesByKind,
    pub owners: Owners,
    pub land_use: Vec<LandUseGroup>,
    /// FHFA's annual house price index, which has whole years only.
    pub price_index: Vec<PriceSeries>,
    /// The day of the latest recorded sale, so the page can say how far a part year goes.
    pub sales_through: NaiveDate,
}

pub fn build(data: &PropertyData) -> Result<Summary> {
    let parcels: Vec<&ParcelRow> = data
        .parcels
        .iter()
        .filter(|p| p.assessed_total.is_some() && p.location.is_some())
        .collect();
    let Some(assessment_year) = parcels.iter().filter_map(|p| p.assessment_year).max() else {
        bail!("no parcel has an assessment year");
    };
    let Some(read_on) = parcels.iter().map(|p| p.fetched_at.date()).max() else {
        bail!("no parcels to summarize");
    };
    let Some(median_home) = median_home(&parcels, &data.values, assessment_year) else {
        bail!("no single-family parcel is assessed in {assessment_year}");
    };
    let Some(sales_through) = sales_through(&data.sales, read_on) else {
        bail!("no recorded sales");
    };
    let sales = one_parcel_sales(&data.sales);
    let Some(fairness) = fairness(&parcels, &sales, &data.values, REVALUATION_YEAR) else {
        bail!("no single-family sale with a price to compare with");
    };
    Ok(Summary {
        read_on,
        assessment_year,
        revaluation_year: REVALUATION_YEAR,
        median_home,
        tax_rates: data.tax_rates.clone(),
        fairness,
        sales: sales_by_year(&parcels, &sales),
        owners: owners(&parcels),
        land_use: land_use(&parcels),
        price_index: price_series(&data.price_index),
        sales_through,
    })
}

/// The latest sale date. One after the day the records were read is a typing mistake.
fn sales_through(sales: &[SaleRow], read_on: NaiveDate) -> Option<NaiveDate> {
    sales
        .iter()
        .map(|s| s.sale_date)
        .filter(|date| *date <= read_on)
        .max()
}

/// The sales that are not part of a deed shared with another parcel. One deed that sells
/// several parcels has a price for the lot, not for each, so it says nothing about any one.
fn one_parcel_sales(sales: &[SaleRow]) -> Vec<SaleRow> {
    let mut parcels_per_deed: HashMap<(&str, NaiveDate), HashSet<&str>> = HashMap::new();
    for sale in sales {
        if let Some(deed) = sale.book_page.as_deref() {
            parcels_per_deed
                .entry((deed, sale.sale_date))
                .or_default()
                .insert(&sale.mblu);
        }
    }
    sales
        .iter()
        .filter(|sale| {
            sale.book_page
                .as_deref()
                .is_none_or(|deed| parcels_per_deed[&(deed, sale.sale_date)].len() == 1)
        })
        .cloned()
        .collect()
}

fn is_single_family(parcel: &ParcelRow) -> bool {
    land_use_group(parcel.land_use.as_deref()) == SINGLE_FAMILY
}

fn is_condo(parcel: &ParcelRow) -> bool {
    land_use_group(parcel.land_use.as_deref()) == CONDO
}

/// The middle value, or the mean of the two in the middle, to the dollar.
pub fn median(mut values: Vec<i64>) -> Option<i64> {
    if values.is_empty() {
        return None;
    }
    values.sort_unstable();
    let mid = values.len() / 2;
    if values.len() % 2 == 1 {
        Some(values[mid])
    } else {
        Some((values[mid - 1] + values[mid] + 1) / 2)
    }
}

/// The median assessed single-family home this year, and the median the same homes had the
/// year before.
fn median_home(parcels: &[&ParcelRow], values: &[ValueRow], year: i32) -> Option<MedianHome> {
    let homes: Vec<&&ParcelRow> = parcels
        .iter()
        .filter(|p| is_single_family(p) && p.assessment_year == Some(year))
        .collect();
    let value = median(
        homes
            .iter()
            .filter_map(|p| p.assessed_total)
            .map(i64::from)
            .collect(),
    )?;
    let last_year: HashMap<&str, i64> = values
        .iter()
        .filter(|v| v.year == year - 1)
        .map(|v| (v.mblu.as_str(), v.total))
        .collect();
    let previous_value = median(
        homes
            .iter()
            .filter_map(|p| last_year.get(p.mblu.as_str()).copied())
            .collect(),
    );
    Some(MedianHome {
        value,
        previous_value,
    })
}

/// The sales study year before a revaluation runs from October to the next September, the
/// same as the state's equalization study, which is also the page's example period.
const STUDY_START_MONTH: u32 = 10;

/// Single-family sales in the 12 whole months, October to September, that end in the
/// revaluation year: the assessed value of each home over what it sold for.
fn fairness(
    parcels: &[&ParcelRow],
    sales: &[SaleRow],
    values: &[ValueRow],
    revaluation_year: i32,
) -> Option<Fairness> {
    let start = NaiveDate::from_ymd_opt(revaluation_year - 1, STUDY_START_MONTH, 1)?;
    let end = NaiveDate::from_ymd_opt(revaluation_year, STUDY_START_MONTH, 1)?;
    // The value set by the revaluation, not today's, once a later year has been assessed.
    let revalued: HashMap<&str, i64> = values
        .iter()
        .filter(|v| v.year == revaluation_year)
        .map(|v| (v.mblu.as_str(), v.total))
        .collect();
    let homes: HashMap<&str, i64> = parcels
        .iter()
        .filter(|p| is_single_family(p))
        .filter_map(|p| {
            let current = (p.assessment_year == Some(revaluation_year))
                .then(|| p.assessed_total.map(i64::from))
                .flatten();
            Some((
                p.mblu.as_str(),
                revalued.get(p.mblu.as_str()).copied().or(current)?,
            ))
        })
        .collect();
    let tenths: Vec<i64> = sales
        .iter()
        .filter(|s| s.sale_date >= start && s.sale_date < end)
        .filter_map(|s| {
            let price = i64::from(s.sale_price.filter(|p| *p >= MARKET_SALE_FLOOR)?);
            let assessed = *homes.get(s.mblu.as_str())?;
            Some((assessed * 1000 + price / 2) / price)
        })
        .collect();
    let median_tenths = i32::try_from(median(tenths.clone())?).ok()?;
    let last_month = end.pred_opt()?;
    Some(Fairness {
        median_ratio: f64::from(median_tenths) / 10.0,
        sales: tenths.len(),
        period: format!(
            "{} to {}",
            start.format("%b %Y"),
            last_month.format("%b %Y")
        ),
        bands: bands(&tenths),
    })
}

/// Equal-width bands of 10 points, from the first one with a sale to the last. A ratio of
/// 200 or more falls in the top band. The ratios are in tenths of a percent.
fn bands(tenths: &[i64]) -> Vec<Band> {
    let mut counts: BTreeMap<i64, usize> = BTreeMap::new();
    for ratio in tenths {
        let percent = (ratio / 10).clamp(0, BAND_CEILING - 1);
        *counts.entry(percent / BAND_WIDTH * BAND_WIDTH).or_default() += 1;
    }
    let (Some(&first), Some(&last)) = (counts.keys().next(), counts.keys().next_back()) else {
        return Vec::new();
    };
    let mut bands = Vec::new();
    let mut low = first;
    while low <= last {
        bands.push(Band {
            low,
            high: low + BAND_WIDTH,
            count: counts.get(&low).copied().unwrap_or(0),
        });
        low += BAND_WIDTH;
    }
    bands
}

fn yearly(sales: &[(i32, i64)]) -> Vec<YearlySales> {
    let mut by_year: BTreeMap<i32, Vec<i64>> = BTreeMap::new();
    for (year, price) in sales {
        by_year.entry(*year).or_default().push(*price);
    }
    by_year
        .into_iter()
        .filter_map(|(year, prices)| {
            let count = prices.len();
            Some(YearlySales {
                year,
                median: median(prices)?,
                count,
            })
        })
        .collect()
}

fn sales_by_year(parcels: &[&ParcelRow], sales: &[SaleRow]) -> SalesByKind {
    let kinds: HashMap<&str, (bool, bool)> = parcels
        .iter()
        .map(|p| (p.mblu.as_str(), (is_single_family(p), is_condo(p))))
        .collect();
    let mut all = Vec::new();
    let mut single_family = Vec::new();
    let mut condo = Vec::new();
    for sale in sales {
        let (Some(price), Some(&(single, is_condo))) =
            (sale.sale_price, kinds.get(sale.mblu.as_str()))
        else {
            continue;
        };
        if price < MARKET_SALE_FLOOR {
            continue;
        }
        let entry = (sale.sale_date.year(), i64::from(price));
        all.push(entry);
        if single {
            single_family.push(entry);
        }
        if is_condo {
            condo.push(entry);
        }
    }
    SalesByKind {
        single_family: yearly(&single_family),
        condo: yearly(&condo),
        all: yearly(&all),
    }
}

/// The rows as one list per series, in the order they arrive.
fn price_series(rows: &[PriceIndexRow]) -> Vec<PriceSeries> {
    rows.chunk_by(|a, b| a.series_id == b.series_id)
        .map(|series| PriceSeries {
            id: series[0].series_id.clone(),
            name: series[0].name.clone(),
            years: series
                .iter()
                .map(|row| YearIndex {
                    year: row.year,
                    index: row.index_value,
                })
                .collect(),
        })
        .collect()
}

fn pattern(words: &str) -> Regex {
    Regex::new(&format!(r"\b(?:{words})\b")).expect("owner pattern is valid")
}

static GOVERNMENT: LazyLock<Regex> = LazyLock::new(|| {
    pattern(
        "CITY OF|TOWN OF|STATE OF|COUNTY OF|UNITED STATES|HOUSING AUTHORITY|SCHOOL DISTRICT|SCHOOL BOARD",
    )
});
static INSTITUTION: LazyLock<Regex> = LazyLock::new(|| {
    pattern(
        "COLLEGE|UNIVERSITY|HOSPITAL|DARTMOUTH.HITCHCOCK|MARY HITCHCOCK|CHURCH OF|BAPTIST CHURCH|DIOCESE|CATHOLIC|METHODIST|EPISCOPAL|LUTHERAN|PRESBYTERIAN|CONGREGATIONAL|SYNAGOGUE|ACADEMY|FOUNDATION|SCHOOL|LIBRARY|CEMETERY|CLUB|SOCIETY|ASSOCIATION|MEDICAL CENTER",
    )
});
static COMPANY: LazyLock<Regex> = LazyLock::new(|| {
    pattern(
        r"LLC|L\.L\.C\.|INC|INCORPORATED|CORP|CORPORATION|COMPANY|LP|LLP|LTD|PARTNERS|PARTNERSHIP|ENTERPRISES|PROPERTIES|HOLDINGS|REALTY|BANK|ASSOCIATES",
    )
});
/// "CO" alone is also the start of "CO-TRUSTEE", so it counts only as a last word.
static COMPANY_CO: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\sCO\.?$").expect("owner pattern is valid"));

/// What an owner's name says it is. A trust with no company word in its name is a family
/// trust, and a private person, so it has no kind.
pub fn owner_kind(name: &str) -> Option<OwnerKind> {
    let name = name.to_uppercase();
    if GOVERNMENT.is_match(&name) {
        Some(OwnerKind::Government)
    } else if INSTITUTION.is_match(&name) {
        Some(OwnerKind::Institution)
    } else if COMPANY.is_match(&name) || COMPANY_CO.is_match(&name) {
        Some(OwnerKind::Company)
    } else {
        None
    }
}

fn owner_key(name: &str) -> String {
    name.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_uppercase()
}

/// `part` over `whole`, rounded to three places.
fn share(part: usize, whole: usize) -> Option<f64> {
    if whole == 0 {
        return None;
    }
    let thousandths = u32::try_from((part * 2000 + whole) / (2 * whole)).ok()?;
    Some(f64::from(thousandths) / 1000.0)
}

fn owners(parcels: &[&ParcelRow]) -> Owners {
    let with_owner: Vec<(&ParcelRow, &str)> = parcels
        .iter()
        .filter_map(|p| Some((*p, p.owner.as_deref()?)))
        .collect();
    let company_owned = |owner: &str| owner_kind(owner) == Some(OwnerKind::Company);
    let companies = with_owner
        .iter()
        .filter(|(_, owner)| company_owned(owner))
        .count();
    let multi: Vec<_> = with_owner
        .iter()
        .filter(|(p, _)| land_use_group(p.land_use.as_deref()) == MULTI_FAMILY)
        .collect();
    let multi_companies = multi
        .iter()
        .filter(|(_, owner)| company_owned(owner))
        .count();

    let mut by_owner: HashMap<String, (String, usize)> = HashMap::new();
    for (_, owner) in &with_owner {
        by_owner
            .entry(owner_key(owner))
            .or_insert_with(|| ((*owner).to_string(), 0))
            .1 += 1;
    }
    let with_5_plus = by_owner
        .values()
        .filter(|(_, n)| *n >= MANY_PARCELS)
        .count();
    let mut largest: Vec<OwnerRow> = by_owner
        .into_values()
        .filter_map(|(name, parcels)| {
            Some(OwnerRow {
                kind: owner_kind(&name)?,
                name,
                parcels,
            })
        })
        .collect();
    largest.sort_by(|a, b| b.parcels.cmp(&a.parcels).then_with(|| a.name.cmp(&b.name)));
    largest.truncate(LARGEST_OWNERS);

    let placed: Vec<bool> = parcels.iter().filter_map(|p| p.mailing_in_town).collect();
    let in_town = placed.iter().filter(|in_town| **in_town).count();
    Owners {
        company_share: share(companies, with_owner.len()).unwrap_or(0.0),
        multi_family_company_share: share(multi_companies, multi.len()),
        with_5_plus,
        mailing: Mailing {
            in_town,
            elsewhere: placed.len() - in_town,
        },
        largest,
    }
}

/// The five groups the page charts. Anything else is "Other".
pub fn land_use_group(code: Option<&str>) -> &'static str {
    let code = code.unwrap_or("").to_uppercase();
    let has = |words: &[&str]| words.iter().any(|w| code.contains(w));
    let is_apartment = code
        .split(|c: char| !c.is_ascii_alphanumeric())
        .any(|word| word == "APT");
    if has(&["CONDO"]) {
        CONDO
    } else if code.trim() == "ONE FAM" {
        SINGLE_FAMILY
    } else if has(&["VAC"]) {
        VACANT
    } else if is_apartment || has(&["MULTI", "APART", "TWO FAM", "THREE FAM", "2 FAM", "3 FAM"]) {
        MULTI_FAMILY
    } else if has(&[
        "COMM",
        "RETAIL",
        "STORE",
        "OFFICE",
        "IND",
        "WAREHOUSE",
        "SHOP",
        "RESTAURANT",
        "HOTEL",
        "MOTEL",
        "BANK",
        "MFG",
    ]) {
        COMMERCIAL
    } else {
        OTHER
    }
}

/// Parcels and assessed dollars per group, the largest by value first and "Other" last.
fn land_use(parcels: &[&ParcelRow]) -> Vec<LandUseGroup> {
    let mut groups: HashMap<&str, (usize, i64)> = HashMap::new();
    for parcel in parcels {
        let entry = groups
            .entry(land_use_group(parcel.land_use.as_deref()))
            .or_default();
        entry.0 += 1;
        entry.1 += i64::from(parcel.assessed_total.unwrap_or(0));
    }
    let mut rows: Vec<LandUseGroup> = groups
        .into_iter()
        .map(|(group, (parcels, value))| LandUseGroup {
            group: group.to_string(),
            parcels,
            value,
        })
        .collect();
    rows.sort_by(|a, b| {
        (a.group == OTHER)
            .cmp(&(b.group == OTHER))
            .then_with(|| b.value.cmp(&a.value))
    });
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    fn day(y: i32, m: u32, d: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(y, m, d).unwrap()
    }

    fn parcel(mblu: &str, land_use: &str, owner: &str, total: i32) -> ParcelRow {
        ParcelRow {
            mblu: mblu.into(),
            location: Some("1 Example St".into()),
            owner: Some(owner.into()),
            co_owner: None,
            mailing_in_town: Some(true),
            mailing_state: Some("NH".into()),
            land_use: Some(land_use.into()),
            zone: None,
            neighborhood: None,
            acres: None,
            year_built: None,
            building_sqft: None,
            bedrooms: None,
            bathrooms: None,
            features: vec![],
            assessed_land: None,
            assessed_building: None,
            assessed_total: Some(total),
            assessment_year: Some(2025),
            detail_url: None,
            fetched_at: day(2026, 11, 23).and_hms_opt(9, 0, 0).unwrap(),
        }
    }

    fn sale(mblu: &str, date: NaiveDate, price: i32) -> SaleRow {
        SaleRow {
            mblu: mblu.into(),
            sale_date: date,
            sale_price: Some(price),
            book_page: None,
        }
    }

    fn data(parcels: Vec<ParcelRow>, sales: Vec<SaleRow>, values: Vec<ValueRow>) -> PropertyData {
        PropertyData {
            parcels,
            sales,
            values,
            tax_rates: vec![],
            price_index: vec![],
        }
    }

    fn index(series_id: &str, year: i32, index_value: f64) -> PriceIndexRow {
        PriceIndexRow {
            series_id: series_id.into(),
            name: series_id.to_uppercase(),
            year,
            index_value,
        }
    }

    #[test]
    fn the_price_index_rows_become_one_list_per_series_in_their_order() {
        let series = price_series(&[
            index("nh", 2024, 100.0),
            index("nh", 2025, 110.0),
            index("us", 2025, 105.0),
        ]);

        let found: Vec<(&str, &str, usize)> = series
            .iter()
            .map(|s| (s.id.as_str(), s.name.as_str(), s.years.len()))
            .collect();
        assert_eq!(found, [("nh", "NH", 2), ("us", "US", 1)]);
        assert_eq!(
            series[0].years[1],
            YearIndex {
                year: 2025,
                index: 110.0
            }
        );
    }

    #[test]
    fn a_sale_dated_after_the_records_were_read_does_not_say_how_far_sales_go() {
        let read_on = day(2026, 11, 23);
        let sales = [
            sale("1", day(2026, 11, 2), 400_000),
            sale("2", read_on, 1),
            sale("3", day(2062, 3, 1), 500_000),
        ];

        assert_eq!(sales_through(&sales, read_on), Some(read_on));
        assert_eq!(sales_through(&sales[2..], read_on), None);
    }

    #[test]
    fn the_median_of_an_even_count_is_the_mean_of_the_middle_two() {
        assert_eq!(median(vec![5, 1, 3]), Some(3));
        assert_eq!(median(vec![1, 2, 3, 4]), Some(3));
        assert_eq!(median(vec![]), None);
    }

    #[test]
    fn the_median_home_is_this_years_median_and_the_same_homes_last_year() {
        let parcels: Vec<ParcelRow> = vec![
            parcel("1", "ONE FAM", "Owner A", 300),
            parcel("2", "ONE FAM", "Owner B", 500),
            parcel("3", "ONE FAM", "Owner C", 400),
            parcel("4", "COMM LAND", "Owner D", 9_000),
        ];
        let values = [
            ValueRow {
                mblu: "1".into(),
                year: 2024,
                total: 100,
            },
            ValueRow {
                mblu: "2".into(),
                year: 2024,
                total: 300,
            },
            ValueRow {
                mblu: "3".into(),
                year: 2024,
                total: 200,
            },
            ValueRow {
                mblu: "2".into(),
                year: 2023,
                total: 1,
            },
        ];
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let home = median_home(&refs, &values, 2025).unwrap();

        assert_eq!(
            home,
            MedianHome {
                value: 400,
                previous_value: Some(200)
            }
        );
    }

    #[test]
    fn fairness_compares_assessed_value_with_sale_price_from_october_to_september_of_the_revaluation_year()
     {
        let parcels = [
            parcel("1", "ONE FAM", "Owner A", 90),
            parcel("2", "ONE FAM", "Owner B", 100),
            parcel("3", "ONE FAM", "Owner C", 110),
            parcel("4", "ONE FAM", "Owner D", 50),
        ];
        let sales = [
            sale("1", day(2025, 3, 1), 100),
            sale("2", day(2025, 6, 1), 100),
            sale("3", day(2025, 9, 30), 100),
            // After the study year ends in September.
            sale("4", day(2025, 10, 5), 100),
            // Before the study year starts in October.
            sale("1", day(2024, 9, 30), 1_000),
            // A transfer with no sale price.
            sale("2", day(2025, 5, 1), 1),
        ];
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let fairness = fairness(&refs, &sales, &[], 2025).unwrap();

        assert_eq!(fairness.sales, 3);
        assert_eq!(fairness.median_ratio, 100.0);
        assert_eq!(fairness.period, "Oct 2024 to Sep 2025");
        assert_eq!(
            fairness.bands,
            vec![
                Band {
                    low: 90,
                    high: 100,
                    count: 1
                },
                Band {
                    low: 100,
                    high: 110,
                    count: 1
                },
                Band {
                    low: 110,
                    high: 120,
                    count: 1
                },
            ]
        );
    }

    #[test]
    fn fairness_uses_the_value_the_revaluation_set_when_a_later_year_is_assessed() {
        let mut home = parcel("1", "ONE FAM", "Owner A", 999);
        home.assessment_year = Some(2026);
        let mut stale = parcel("2", "ONE FAM", "Owner B", 999);
        stale.assessment_year = Some(2026);
        let values = [ValueRow {
            mblu: "1".into(),
            year: 2025,
            total: 90,
        }];
        let sales = [
            sale("1", day(2025, 3, 1), 100),
            sale("2", day(2025, 3, 1), 100),
        ];
        let refs: Vec<&ParcelRow> = vec![&home, &stale];

        let fairness = fairness(&refs, &sales, &values, 2025).unwrap();

        // The second parcel has no 2025 value, so it is left out rather than read at 2026's.
        assert_eq!((fairness.sales, fairness.median_ratio), (1, 90.0));
    }

    #[test]
    fn a_huge_ratio_falls_in_the_top_band() {
        let bands = bands(&[950, 50_000]);
        assert_eq!(
            bands.last().unwrap(),
            &Band {
                low: 190,
                high: 200,
                count: 1
            }
        );
        assert_eq!(bands.first().unwrap().low, 90);
        assert_eq!(bands.len(), 11);
    }

    #[test]
    fn sales_are_counted_by_year_and_kind_and_skip_transfers() {
        let parcels = [
            parcel("1", "ONE FAM", "Owner A", 1),
            parcel("2", "RES CONDO", "Owner B", 1),
            parcel("3", "COMM LAND", "Owner C", 1),
        ];
        let sales = [
            sale("1", day(2024, 1, 1), 300),
            sale("1", day(2024, 2, 1), 500),
            sale("2", day(2024, 3, 1), 200),
            sale("3", day(2025, 3, 1), 900),
            sale("3", day(2025, 4, 1), 5),
        ];
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let by_year = sales_by_year(&refs, &sales);

        assert_eq!(
            by_year.single_family,
            vec![YearlySales {
                year: 2024,
                median: 400,
                count: 2
            }]
        );
        assert_eq!(
            by_year.condo,
            vec![YearlySales {
                year: 2024,
                median: 200,
                count: 1
            }]
        );
        assert_eq!(
            by_year.all,
            vec![
                YearlySales {
                    year: 2024,
                    median: 300,
                    count: 3
                },
                YearlySales {
                    year: 2025,
                    median: 900,
                    count: 1
                },
            ]
        );
    }

    #[test]
    fn an_owner_is_a_company_an_institution_or_government_by_its_name() {
        assert_eq!(owner_kind("Example Holdings LLC"), Some(OwnerKind::Company));
        assert_eq!(owner_kind("EXAMPLE REALTY TRUST"), Some(OwnerKind::Company));
        assert_eq!(owner_kind("Sample College"), Some(OwnerKind::Institution));
        assert_eq!(owner_kind("CITY OF EXAMPLE"), Some(OwnerKind::Government));
        assert_eq!(
            owner_kind("SAMPLE HOUSING AUTHORITY"),
            Some(OwnerKind::Government)
        );
    }

    #[test]
    fn a_surname_or_a_co_trustee_is_not_a_company_or_an_institution() {
        assert_eq!(owner_kind("EXAMPLE JANE CO-TRUSTEE"), None);
        assert_eq!(owner_kind("CHURCH, JANE R"), None);
        assert_eq!(owner_kind("HITCHCOCK, MARY"), None);
        assert_eq!(owner_kind("SAMPLE, JOHN & EXAMPLE CHURCH"), None);
        assert_eq!(owner_kind("EXAMPLE JOHN & CO-TRUSTEE"), None);
        assert_eq!(owner_kind("EXAMPLE JOHN AND CO-TRUSTEES"), None);
        assert_eq!(owner_kind("EXAMPLE JOHN TRUSTEE & CO TRS"), None);
        assert_eq!(owner_kind("PARISH JOHN A"), None);
        assert_eq!(owner_kind("BAPTIST JANE"), None);
    }

    #[test]
    fn a_company_with_co_as_a_word_and_a_real_church_or_hospital_have_a_kind() {
        assert_eq!(owner_kind("EXAMPLE & CO"), Some(OwnerKind::Company));
        assert_eq!(
            owner_kind("EXAMPLE FIRST BAPTIST CHURCH"),
            Some(OwnerKind::Institution)
        );
        assert_eq!(owner_kind("EXAMPLE BROS CO"), Some(OwnerKind::Company));
        assert_eq!(
            owner_kind("FIRST CHURCH OF EXAMPLE"),
            Some(OwnerKind::Institution)
        );
        assert_eq!(
            owner_kind("MARY HITCHCOCK MEMORIAL HOSPITAL"),
            Some(OwnerKind::Institution)
        );
        assert_eq!(
            owner_kind("DARTMOUTH-HITCHCOCK CLINIC"),
            Some(OwnerKind::Institution)
        );
    }

    #[test]
    fn a_family_trust_and_a_person_are_not_a_kind_of_owner() {
        assert_eq!(owner_kind("EXAMPLE FAMILY TRUST"), None);
        assert_eq!(owner_kind("Owner A"), None);
        assert_eq!(owner_kind("SMITH, JANE R"), None);
    }

    #[test]
    fn the_owner_figures_count_companies_big_owners_and_where_they_get_mail() {
        let mut parcels: Vec<ParcelRow> = (0..5)
            .map(|i| parcel(&format!("c{i}"), "APARTMENTS", "Example Holdings LLC", 1))
            .collect();
        parcels.push(parcel("m1", "MULTI FAM", "Owner A", 1));
        parcels.push(parcel("p1", "ONE FAM", "Owner B", 1));
        parcels.push(parcel("p2", "ONE FAM", "Owner B", 1));
        parcels[6].mailing_in_town = Some(false);
        parcels[6].mailing_state = Some("VT".into());
        parcels[0].mailing_in_town = None;
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let owners = owners(&refs);

        assert_eq!(owners.company_share, 0.625);
        assert_eq!(owners.multi_family_company_share, Some(0.833));
        assert_eq!(owners.with_5_plus, 1);
        assert_eq!(
            owners.mailing,
            Mailing {
                in_town: 6,
                elsewhere: 1
            }
        );
        assert_eq!(
            owners.largest,
            vec![OwnerRow {
                name: "Example Holdings LLC".into(),
                parcels: 5,
                kind: OwnerKind::Company
            }]
        );
    }

    #[test]
    fn the_largest_owners_never_list_a_private_person() {
        let parcels: Vec<ParcelRow> = (0..6)
            .map(|i| parcel(&format!("p{i}"), "ONE FAM", "Owner A", 1))
            .collect();
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let owners = owners(&refs);

        assert_eq!(owners.with_5_plus, 1);
        assert_eq!(owners.largest, []);
    }

    #[test]
    fn the_assessors_apartment_code_is_multi_family() {
        assert_eq!(land_use_group(Some("APT 9+UP")), "Multi-family");
        assert_eq!(
            land_use_group(Some("RAPT SHOP")),
            "Commercial and industrial"
        );
    }

    #[test]
    fn a_deed_that_sold_two_parcels_is_left_out_of_the_sales_figures() {
        let mut shared_a = sale("1", day(2025, 3, 1), 900);
        let mut shared_b = sale("2", day(2025, 3, 1), 900);
        shared_a.book_page = Some("Book 1, Page 2".into());
        shared_b.book_page = Some("Book 1, Page 2".into());
        let mut alone = sale("3", day(2025, 3, 1), 300);
        alone.book_page = Some("Book 3, Page 4".into());
        let no_deed = sale("4", day(2025, 3, 1), 400);

        let kept = one_parcel_sales(&[shared_a, shared_b, alone, no_deed]);

        let parcels: Vec<&str> = kept.iter().map(|s| s.mblu.as_str()).collect();
        assert_eq!(parcels, ["3", "4"]);
    }

    #[test]
    fn land_use_codes_fold_into_five_groups_and_other() {
        assert_eq!(land_use_group(Some("ONE FAM")), "Single-family");
        assert_eq!(land_use_group(Some("RES CONDO")), "Condominium");
        assert_eq!(land_use_group(Some("MULTI FAM")), "Multi-family");
        assert_eq!(
            land_use_group(Some("COMM BLDG")),
            "Commercial and industrial"
        );
        assert_eq!(land_use_group(Some("RES VAC LAND")), "Vacant land");
        assert_eq!(land_use_group(Some("EXEMPT")), "Other");
        assert_eq!(land_use_group(None), "Other");
    }

    #[test]
    fn the_land_use_mix_puts_the_biggest_first_and_other_last() {
        let parcels = [
            parcel("1", "EXEMPT", "Owner A", 9_000),
            parcel("2", "ONE FAM", "Owner B", 100),
            parcel("3", "ONE FAM", "Owner C", 200),
            parcel("4", "COMM BLDG", "Owner D", 1_000),
        ];
        let refs: Vec<&ParcelRow> = parcels.iter().collect();

        let mix = land_use(&refs);

        let names: Vec<&str> = mix.iter().map(|g| g.group.as_str()).collect();
        assert_eq!(
            names,
            ["Commercial and industrial", "Single-family", "Other"]
        );
        assert_eq!((mix[1].parcels, mix[1].value), (2, 300));
    }

    #[test]
    fn the_summary_says_when_the_assessor_data_was_read() {
        let parcels = [parcel("1", "ONE FAM", "Owner A", 100)];
        let sales = [
            sale("1", day(2025, 3, 1), 100),
            sale("1", day(2025, 5, 1), 100),
        ];
        let summary = build(&data(parcels.to_vec(), sales.to_vec(), vec![])).unwrap();
        assert_eq!(summary.read_on, day(2026, 11, 23));
        assert_eq!(summary.assessment_year, 2025);
        let json = serde_json::to_value(&summary).unwrap();
        assert_eq!(json["owners"]["largest"], serde_json::json!([]));
    }

    #[test]
    fn the_summary_carries_the_tax_rates_the_revaluation_year_and_no_rates_as_an_empty_list() {
        let parcels = [parcel("1", "ONE FAM", "Owner A", 100)];
        let sales = [
            sale("1", day(2025, 3, 1), 100),
            sale("1", day(2025, 5, 1), 100),
        ];
        let mut input = data(parcels.to_vec(), sales.to_vec(), vec![]);

        let none = serde_json::to_value(build(&input).unwrap()).unwrap();
        input.tax_rates = vec![TaxRateRow {
            year: 2030,
            county: 1.0,
            city: 5.0,
            local_school: 3.0,
            state_school: 1.0,
            total: 10.0,
            ratio: None,
        }];
        let some = serde_json::to_value(build(&input).unwrap()).unwrap();

        assert_eq!(none["tax_rates"], serde_json::json!([]));
        assert_eq!(none["revaluation_year"], 2025);
        assert_eq!(some["tax_rates"][0]["city"], 5.0);
        assert_eq!(some["tax_rates"][0]["ratio"], serde_json::Value::Null);
    }

    #[test]
    fn a_summary_with_no_single_family_sales_is_an_error() {
        let parcels = [parcel("1", "ONE FAM", "Owner A", 100)];
        assert!(build(&data(parcels.to_vec(), vec![], vec![])).is_err());
    }
}
