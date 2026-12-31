//! The properties export for a small made-up town, compared with the files in
//! `tests/export-fixture/properties/`. The frontend test `report-gen-contract.test.ts` parses
//! the same files with the zod schemas, so a shape the schemas reject fails a test here.
//!
//! After a deliberate change to the export, run `UPDATE_EXPORT_FIXTURE=1 cargo test` to
//! rewrite the files, and read the diff.

use chrono::NaiveDate;
use std::path::PathBuf;

use crate::output;
use crate::properties::{
    self, ParcelRow, PriceIndexRow, PropertyData, SaleRow, TaxRateRow, ValueRow,
};
use crate::property_summary;

fn day(y: i32, m: u32, d: u32) -> NaiveDate {
    NaiveDate::from_ymd_opt(y, m, d).unwrap()
}

fn parcel(mblu: &str, land_use: &str, owner: &str, total: i32) -> ParcelRow {
    ParcelRow {
        mblu: mblu.into(),
        location: Some("12 Example St".into()),
        owner: Some(owner.into()),
        co_owner: None,
        mailing_in_town: Some(true),
        mailing_state: Some("NH".into()),
        land_use: Some(land_use.into()),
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
        assessed_total: Some(total),
        assessment_year: Some(2025),
        detail_url: Some("https://gis.vgsi.com/lebanonnh/Parcel.aspx?pid=1".into()),
        fetched_at: day(2026, 11, 23).and_hms_opt(9, 0, 0).unwrap(),
    }
}

fn sale(mblu: &str, date: NaiveDate, price: i32) -> SaleRow {
    SaleRow {
        mblu: mblu.into(),
        sale_date: date,
        sale_price: Some(price),
        book_page: Some(format!("Book {mblu}, Page 1")),
    }
}

/// A parcel the assessor card says little about.
fn bare_parcel() -> ParcelRow {
    let mut bare = parcel("00/04/000//", "EXEMPT", "Example Holdings LLC", 100_000);
    bare.co_owner = None;
    bare.mailing_in_town = None;
    bare.mailing_state = None;
    bare.zone = None;
    bare.neighborhood = None;
    bare.acres = None;
    bare.year_built = None;
    bare.building_sqft = None;
    bare.bedrooms = None;
    bare.bathrooms = None;
    bare.features = vec![];
    bare.assessed_land = None;
    bare.assessed_building = None;
    bare.detail_url = None;
    bare
}

fn mailed_from(mut parcel: ParcelRow, in_town: bool, state: Option<&str>) -> ParcelRow {
    parcel.mailing_in_town = Some(in_town);
    parcel.mailing_state = state.map(Into::into);
    parcel
}

fn town() -> PropertyData {
    PropertyData {
        parcels: vec![
            parcel("00/00/000//", "ONE FAM", "Owner A", 469_700),
            parcel("00/01/000//", "ONE FAM", "Owner B", 350_000),
            mailed_from(
                parcel("00/02/000//", "APT 9+UP", "Example Holdings LLC", 900_000),
                false,
                None,
            ),
            mailed_from(
                parcel("00/03/000//", "RES CONDO", "Sample College", 250_000),
                false,
                Some("VT"),
            ),
            bare_parcel(),
        ],
        sales: vec![
            sale("00/00/000//", day(2025, 2, 1), 455_000),
            sale("00/01/000//", day(2025, 5, 1), 400_000),
            sale("00/02/000//", day(2021, 6, 14), 800_000),
            sale("00/03/000//", day(2025, 7, 1), 5),
        ],
        values: vec![
            ValueRow {
                mblu: "00/00/000//".into(),
                year: 2024,
                total: 341_800,
            },
            ValueRow {
                mblu: "00/01/000//".into(),
                year: 2024,
                total: 300_000,
            },
        ],
        tax_rates: vec![TaxRateRow {
            year: 2025,
            county: 1.13,
            city: 8.10,
            local_school: 11.16,
            state_school: 1.14,
            total: 21.53,
            ratio: Some(97.9),
        }],
        price_index: ["lebanon_area", "us"]
            .into_iter()
            .flat_map(|series_id| {
                [(2024, 200.0), (2025, 210.5)].map(|(year, index_value)| PriceIndexRow {
                    series_id: series_id.into(),
                    name: "Sample series".into(),
                    year,
                    index_value,
                })
            })
            .collect(),
    }
}

fn fixture_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/export-fixture/properties")
}

fn read_json(dir: &std::path::Path, name: &str) -> serde_json::Value {
    let text = std::fs::read_to_string(dir.join(name))
        .unwrap_or_else(|_| panic!("{name} is missing from {}", dir.display()));
    serde_json::from_str(&text).unwrap()
}

#[test]
fn the_export_matches_the_files_the_frontend_test_parses() {
    let data = town();
    let out = tempfile::tempdir().unwrap();
    properties::write(out.path(), &data).unwrap();
    let summary = property_summary::build(&data).unwrap();
    output::write_json(out.path(), "summary.json", &summary).unwrap();
    let owners = property_summary::owner_list(&data).unwrap();
    output::write_json_compact(out.path(), "owners.json", &owners).unwrap();
    output::write_json(out.path(), "zones.json", &properties::ZONES_STUB).unwrap();

    if std::env::var("UPDATE_EXPORT_FIXTURE").is_ok() {
        std::fs::remove_dir_all(fixture_dir()).ok();
        std::fs::create_dir_all(fixture_dir()).unwrap();
        for entry in std::fs::read_dir(out.path()).unwrap() {
            let path = entry.unwrap().path();
            std::fs::copy(&path, fixture_dir().join(path.file_name().unwrap())).unwrap();
        }
    }

    let mut written: Vec<String> = std::fs::read_dir(out.path())
        .unwrap()
        .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
        .collect();
    written.sort();
    for name in &written {
        assert_eq!(
            read_json(out.path(), name),
            read_json(&fixture_dir(), name),
            "{name} differs from the committed fixture. If the change is deliberate, run \
             UPDATE_EXPORT_FIXTURE=1 cargo test"
        );
    }
    assert_eq!(
        written.len(),
        std::fs::read_dir(fixture_dir()).unwrap().count()
    );
}
