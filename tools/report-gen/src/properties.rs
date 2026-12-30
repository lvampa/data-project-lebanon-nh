//! `properties/index.json` and one file per parcel, in the shapes of `propertyIndexSchema`
//! and `parcelDetailSchema` in `frontend/shared/lib/schemas.ts`. Everything is read from the
//! `public_properties`, `public_property_values` and `public_property_sales` views.
//!
//! The permits, flood, board mentions and owner company blocks are left out of a parcel's
//! file, because a stub with no rows would say "No permits" or "Not in a flood area", which
//! nothing has checked. The schema makes them optional.

use anyhow::Result;
use chrono::{NaiveDate, NaiveDateTime};
use serde::Serialize;
use sqlx::PgPool;
use std::collections::{HashMap, HashSet};
use std::path::Path;

use crate::output;

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct ParcelRow {
    pub mblu: String,
    pub location: Option<String>,
    pub owner: Option<String>,
    pub co_owner: Option<String>,
    pub mailing_in_town: Option<bool>,
    pub mailing_state: Option<String>,
    pub land_use: Option<String>,
    pub zone: Option<String>,
    pub neighborhood: Option<String>,
    pub acres: Option<f64>,
    pub year_built: Option<i32>,
    pub building_sqft: Option<i32>,
    pub bedrooms: Option<i32>,
    pub bathrooms: Option<f64>,
    pub features: Vec<String>,
    pub assessed_land: Option<i32>,
    pub assessed_building: Option<i32>,
    pub assessed_total: Option<i32>,
    pub assessment_year: Option<i32>,
    pub detail_url: Option<String>,
    pub fetched_at: NaiveDateTime,
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct SaleRow {
    pub mblu: String,
    pub sale_date: NaiveDate,
    pub sale_price: Option<i32>,
    pub book_page: Option<String>,
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct ValueRow {
    pub mblu: String,
    pub year: i32,
    pub total: i64,
}

/// A year's tax rate, in dollars per $1,000 of assessed value, named as the page names it.
#[derive(Debug, Clone, PartialEq, Serialize, sqlx::FromRow)]
pub struct TaxRateRow {
    pub year: i32,
    pub county: f64,
    pub city: f64,
    pub local_school: f64,
    pub state_school: f64,
    pub total: f64,
    /// In percent, or null while the city has not set it.
    pub ratio: Option<f64>,
}

/// One year of an FHFA house price index series.
#[derive(Debug, Clone, sqlx::FromRow)]
pub struct PriceIndexRow {
    pub series_id: String,
    pub name: String,
    pub year: i32,
    pub index_value: f64,
}

/// Everything the export reads, so the summary and the files see the same rows.
pub struct PropertyData {
    pub parcels: Vec<ParcelRow>,
    pub sales: Vec<SaleRow>,
    pub values: Vec<ValueRow>,
    pub tax_rates: Vec<TaxRateRow>,
    /// Each series' years together and oldest first.
    pub price_index: Vec<PriceIndexRow>,
}

pub async fn fetch(pool: &PgPool) -> Result<PropertyData> {
    Ok(PropertyData {
        parcels: sqlx::query_as(include_str!("properties_sql/parcels.sql"))
            .fetch_all(pool)
            .await?,
        sales: sqlx::query_as(include_str!("properties_sql/sales.sql"))
            .fetch_all(pool)
            .await?,
        values: sqlx::query_as(include_str!("properties_sql/values.sql"))
            .fetch_all(pool)
            .await?,
        tax_rates: sqlx::query_as(include_str!("properties_sql/tax_rates.sql"))
            .fetch_all(pool)
            .await?,
        price_index: sqlx::query_as(include_str!("price_sql/price_index.sql"))
            .fetch_all(pool)
            .await?,
    })
}

#[derive(Debug, PartialEq, Serialize)]
pub struct IndexRow {
    pub mblu: String,
    pub location: String,
    pub land_use: Option<String>,
    pub assessed: Option<i32>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Assessed {
    pub year: i32,
    pub land: Option<i32>,
    pub building: Option<i32>,
    pub total: i32,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct YearValue {
    pub year: i32,
    pub total: i64,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Mailing {
    pub in_town: bool,
    pub state: Option<String>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Sale {
    pub date: NaiveDate,
    pub price: Option<i32>,
    pub deed: Option<String>,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct ParcelDetail {
    pub mblu: String,
    pub location: String,
    pub land_use: Option<String>,
    pub zone: Option<String>,
    pub neighborhood: Option<String>,
    pub assessed: Assessed,
    pub value_history: Vec<YearValue>,
    pub owner: Option<String>,
    pub co_owner: Option<String>,
    pub mailing: Option<Mailing>,
    pub sales: Vec<Sale>,
    pub year_built: Option<i32>,
    pub acres: Option<f64>,
    pub building_sqft: Option<i32>,
    pub bedrooms: Option<i32>,
    pub bathrooms: Option<f64>,
    pub features: Vec<String>,
    pub record_url: Option<String>,
    pub read_on: NaiveDate,
}

/// The parcel's file name: its MBLU with each "/" turned into "-", as `parcelFile` in the
/// frontend does. The frontend encodes the name for the URL, and the bucket decodes it.
pub fn file_name(mblu: &str) -> String {
    format!("{}.json", mblu.replace('/', "-"))
}

pub fn index_row(parcel: &ParcelRow) -> Option<IndexRow> {
    Some(IndexRow {
        mblu: parcel.mblu.clone(),
        location: parcel.location.clone().filter(|l| !l.is_empty())?,
        land_use: parcel.land_use.clone(),
        assessed: parcel.assessed_total,
    })
}

pub fn detail(
    parcel: &ParcelRow,
    values: &[&ValueRow],
    sales: &[&SaleRow],
) -> Option<ParcelDetail> {
    let location = parcel.location.clone().filter(|l| !l.is_empty())?;
    let mailing = parcel.mailing_in_town.map(|in_town| Mailing {
        in_town,
        state: parcel.mailing_state.clone(),
    });
    Some(ParcelDetail {
        mblu: parcel.mblu.clone(),
        location,
        land_use: parcel.land_use.clone(),
        zone: parcel.zone.clone(),
        neighborhood: parcel.neighborhood.clone(),
        assessed: Assessed {
            year: parcel.assessment_year?,
            land: parcel.assessed_land,
            building: parcel.assessed_building,
            total: parcel.assessed_total?,
        },
        value_history: values
            .iter()
            .map(|v| YearValue {
                year: v.year,
                total: v.total,
            })
            .collect(),
        owner: parcel.owner.clone(),
        co_owner: parcel.co_owner.clone(),
        mailing,
        sales: sales
            .iter()
            .map(|s| Sale {
                date: s.sale_date,
                price: s.sale_price,
                deed: s.book_page.clone(),
            })
            .collect(),
        year_built: parcel.year_built,
        acres: parcel.acres,
        building_sqft: parcel.building_sqft,
        bedrooms: parcel.bedrooms,
        bathrooms: parcel.bathrooms,
        features: parcel.features.clone(),
        record_url: parcel.detail_url.clone(),
        read_on: parcel.fetched_at.date(),
    })
}

fn group_by_mblu<T>(rows: &[T], key: impl Fn(&T) -> &str) -> HashMap<&str, Vec<&T>> {
    let mut grouped: HashMap<&str, Vec<&T>> = HashMap::new();
    for row in rows {
        grouped.entry(key(row)).or_default().push(row);
    }
    grouped
}

/// Whether `write` makes a file for the parcel, so the summary counts and the owner lists link
/// only to parcels that have one.
pub fn has_file(parcel: &ParcelRow) -> bool {
    detail(parcel, &[], &[]).is_some()
}

/// What was written: the parcels in the index, and the parcels left out for a missing field.
pub struct Written {
    pub parcels: usize,
    pub skipped: usize,
}

/// `zones.json`, with no zones until there is a source for what each code allows. The page
/// fetches the file, and `stub` says it is not built.
#[derive(Debug, Serialize)]
pub struct ZonesFile {
    pub stub: bool,
    pub zones: Vec<serde_json::Value>,
}

pub const ZONES_STUB: ZonesFile = ZonesFile {
    stub: true,
    zones: Vec::new(),
};

/// Empties `properties/` and writes the index and one file per parcel. The summary and the
/// zones file go in the same folder, so they are written after this.
pub fn write(dir: &Path, data: &PropertyData) -> Result<Written> {
    output::reset_dir(dir)?;
    let values = group_by_mblu(&data.values, |v| &v.mblu);
    let sales = group_by_mblu(&data.sales, |s| &s.mblu);
    let no_values: Vec<&ValueRow> = Vec::new();
    let no_sales: Vec<&SaleRow> = Vec::new();

    let mut index = Vec::new();
    let mut skipped = 0;
    let mut names = HashSet::new();
    for parcel in &data.parcels {
        let mblu = parcel.mblu.as_str();
        let detail = detail(
            parcel,
            values.get(mblu).unwrap_or(&no_values),
            sales.get(mblu).unwrap_or(&no_sales),
        );
        match (index_row(parcel), detail) {
            (Some(row), Some(detail)) => {
                anyhow::ensure!(
                    names.insert(file_name(mblu)),
                    "two parcels share the file name {}",
                    file_name(mblu)
                );
                output::write_json_compact(dir, &file_name(mblu), &detail)?;
                index.push(row);
            }
            _ => skipped += 1,
        }
    }
    output::write_json_compact(dir, "index.json", &index)?;
    Ok(Written {
        parcels: index.len(),
        skipped,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parcel() -> ParcelRow {
        ParcelRow {
            mblu: "00/00/000//".into(),
            location: Some("12 Example St".into()),
            owner: Some("Owner A".into()),
            co_owner: None,
            mailing_in_town: Some(true),
            mailing_state: Some("NH".into()),
            land_use: Some("ONE FAM".into()),
            zone: Some("R1".into()),
            neighborhood: Some("40".into()),
            acres: Some(0.42),
            year_built: Some(1974),
            building_sqft: Some(1850),
            bedrooms: Some(3),
            bathrooms: Some(2.5),
            features: vec!["Shed".into()],
            assessed_land: Some(140_910),
            assessed_building: Some(328_790),
            assessed_total: Some(469_700),
            assessment_year: Some(2025),
            detail_url: Some("https://example.org/record/1".into()),
            fetched_at: NaiveDate::from_ymd_opt(2026, 11, 23)
                .unwrap()
                .and_hms_opt(9, 0, 0)
                .unwrap(),
        }
    }

    #[test]
    fn a_parcel_file_is_named_by_its_mblu_with_dashes_for_slashes() {
        assert_eq!(file_name("00/00/000//"), "00-00-000--.json");
        assert_eq!(file_name("12/3/4/5/6"), "12-3-4-5-6.json");
    }

    #[test]
    fn the_index_row_has_the_address_type_and_assessed_value() {
        let row = index_row(&parcel()).unwrap();
        assert_eq!(
            serde_json::to_value(&row).unwrap(),
            serde_json::json!({
                "mblu": "00/00/000//",
                "location": "12 Example St",
                "land_use": "ONE FAM",
                "assessed": 469_700,
            })
        );
    }

    #[test]
    fn a_parcel_with_no_address_or_assessment_is_left_out() {
        let mut no_address = parcel();
        no_address.location = None;
        let mut no_total = parcel();
        no_total.assessed_total = None;
        let mut no_year = parcel();
        no_year.assessment_year = None;
        assert!(detail(&no_year, &[], &[]).is_none());
        assert!(index_row(&no_address).is_none());
        assert!(detail(&no_total, &[], &[]).is_none());
    }

    #[test]
    fn the_detail_carries_history_sales_and_the_day_the_page_was_read() {
        let values = [ValueRow {
            mblu: "00/00/000//".into(),
            year: 2024,
            total: 341_800,
        }];
        let sales = [SaleRow {
            mblu: "00/00/000//".into(),
            sale_date: NaiveDate::from_ymd_opt(2021, 6, 14).unwrap(),
            sale_price: Some(455_000),
            book_page: Some("Book 0000, Page 000".into()),
        }];
        let detail = detail(&parcel(), &[&values[0]], &[&sales[0]]).unwrap();
        let json = serde_json::to_value(&detail).unwrap();

        assert_eq!(json["value_history"][0]["total"], 341_800);
        assert_eq!(json["sales"][0]["date"], "2021-06-14");
        assert_eq!(json["sales"][0]["deed"], "Book 0000, Page 000");
        assert_eq!(json["read_on"], "2026-11-23");
        assert_eq!(
            json["mailing"],
            serde_json::json!({"in_town": true, "state": "NH"})
        );
        assert_eq!(json["assessed"]["year"], 2025);
        assert_eq!(json["record_url"], "https://example.org/record/1");
    }

    #[test]
    fn a_parcel_with_no_mailing_address_has_no_mailing_block() {
        let mut p = parcel();
        p.mailing_in_town = None;
        p.mailing_state = None;
        assert!(detail(&p, &[], &[]).unwrap().mailing.is_none());
    }

    #[test]
    fn a_mailing_address_with_no_state_still_says_whether_it_is_in_town() {
        let mut p = parcel();
        p.mailing_in_town = Some(false);
        p.mailing_state = None;
        let json = serde_json::to_value(detail(&p, &[], &[]).unwrap()).unwrap();
        assert_eq!(
            json["mailing"],
            serde_json::json!({"in_town": false, "state": null})
        );
    }

    #[test]
    fn the_blocks_with_no_source_are_left_out_of_the_file() {
        let json = serde_json::to_value(detail(&parcel(), &[], &[]).unwrap()).unwrap();
        for block in ["permits", "flood", "board_mentions", "owner_company"] {
            assert!(json.get(block).is_none(), "{block} should be omitted");
        }
    }

    #[test]
    fn the_zones_file_is_a_stub_with_no_zones() {
        assert_eq!(
            serde_json::to_value(&ZONES_STUB).unwrap(),
            serde_json::json!({"stub": true, "zones": []})
        );
    }

    #[test]
    fn two_parcels_that_map_to_one_file_name_are_an_error() {
        let mut other = parcel();
        other.mblu = "00-00-000--".into();
        let data = PropertyData {
            parcels: vec![parcel(), other],
            sales: vec![],
            values: vec![],
            tax_rates: vec![],
            price_index: vec![],
        };
        let dir = tempfile::tempdir().unwrap();

        assert!(write(dir.path(), &data).is_err());
    }

    #[test]
    fn write_makes_the_index_and_a_file_per_parcel_and_counts_the_skipped() {
        let mut bare = parcel();
        bare.mblu = "00/01/000//".into();
        bare.location = None;
        let data = PropertyData {
            parcels: vec![parcel(), bare],
            sales: vec![],
            values: vec![],
            tax_rates: vec![],
            price_index: vec![],
        };
        let dir = tempfile::tempdir().unwrap();

        let written = write(dir.path(), &data).unwrap();

        assert_eq!((written.parcels, written.skipped), (1, 1));
        assert!(dir.path().join("00-00-000--.json").is_file());
        assert!(!dir.path().join("00-01-000--.json").exists());
        let index: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(dir.path().join("index.json")).unwrap())
                .unwrap();
        assert_eq!(index.as_array().unwrap().len(), 1);
    }
}
