use super::*;
use crate::db::Address;
use std::fs;
use std::path::PathBuf;

fn slug(name: &str) -> String {
    name.to_lowercase().replace(' ', "-")
}

fn row(name: &str, kind: &str, count: i64) -> PlaceRow {
    PlaceRow {
        address: Address {
            id: slug(name),
            kind: kind.into(),
            raw_address: name.into(),
            normalized_address: Some(name.into()),
            count,
            place_total: None,
            traffic_count: 0,
            nearby_traffic: 0,
            lat: 43.64,
            lng: -72.25,
            precision: "exact".into(),
            street_id: None,
            hidden: false,
            roads: Vec::new(),
        },
        card: "{}".into(),
        entries: "[]".into(),
        stat_entries: "[]".into(),
    }
}

fn road(name: &str, count: i64) -> PlaceRow {
    row(name, "road", count)
}

/// A place with no pin of its own, listed on the street `street`.
fn listed_on(street: &str, name: &str, count: i64) -> PlaceRow {
    let mut place = row(name, "place", count);
    place.address.hidden = true;
    place.address.street_id = Some(slug(street));
    place
}

/// Each road's name and total, as the frontend sums them with no filter: every pin's count,
/// with the places listed on it, added to each road in its list. Busiest first.
fn totals(mut places: Vec<PlaceRow>) -> Vec<(String, i64)> {
    let roads = assign(&mut places);
    let mut listed: HashMap<String, i64> = HashMap::new();
    for place in &places {
        if let Some(street) = &place.address.street_id {
            *listed.entry(street.clone()).or_default() += place.address.count;
        }
    }
    let mut sums: HashMap<&str, i64> = HashMap::new();
    for place in &places {
        let address = &place.address;
        let n = address.count + listed.get(&address.id).copied().unwrap_or(0);
        for id in &address.roads {
            *sums.entry(id).or_default() += n;
        }
    }
    let mut result: Vec<(String, i64)> = roads
        .into_iter()
        .map(|road| (road.name, sums[road.id.as_str()]))
        .collect();
    result.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    result
}

fn total_of(result: &[(String, i64)], name: &str) -> i64 {
    result.iter().find(|(n, _)| n == name).unwrap().1
}

fn pair(name: &str, total: i64) -> (String, i64) {
    (name.to_owned(), total)
}

fn no_roads() -> HashSet<String> {
    HashSet::new()
}

// --- route keys ---

#[test]
fn a_route_has_one_key_however_it_is_spelled() {
    for (name, key) in [
        ("I-89", "I 89"),
        ("I-89 South", "I 89"),
        ("Route 120 North", "NH 120"),
        ("Interstate 89", "I 89"),
        ("NH Route 120", "NH 120"),
        ("Route 120", "NH 120"),
        ("NH 120", "NH 120"),
        ("US Route 4", "US 4"),
        ("U.S. 4", "US 4"),
    ] {
        assert_eq!(route_key(name, &no_roads()).as_deref(), Some(key), "{name}");
    }
}

#[test]
fn a_bare_route_4_is_the_federal_road_when_only_that_one_is_named() {
    let federal: HashSet<String> = ["US 4".to_owned()].into();
    let both: HashSet<String> = ["US 4".to_owned(), "NH 4".to_owned()].into();
    assert_eq!(route_key("Route 4", &federal).as_deref(), Some("US 4"));
    assert_eq!(route_key("Route 4", &both).as_deref(), Some("NH 4"));
    assert_eq!(route_key("Route 4", &no_roads()).as_deref(), Some("NH 4"));
}

#[test]
fn a_street_has_no_route_key_and_is_keyed_by_its_lower_case_name() {
    assert_eq!(route_key("Main St", &no_roads()), None);
    assert_eq!(road_key("Main St", &no_roads()), "main st");
}

/// The names `shared/locations/tests/route_cases.json` lists, which the Python route reader
/// must read the same way. A bare route has two refs there, and one key here.
#[test]
fn the_routes_read_the_way_shared_locations_reads_them() {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../shared/locations/tests/route_cases.json");
    let cases: Vec<serde_json::Value> =
        serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap();
    assert!(cases.len() >= 10);
    for case in cases {
        let text = case["text"].as_str().unwrap();
        let refs: Vec<&str> = case["refs"]
            .as_array()
            .unwrap()
            .iter()
            .map(|r| r.as_str().unwrap())
            .collect();
        match route_key(text, &no_roads()) {
            Some(key) => assert!(
                refs.contains(&key.as_str()),
                "{text}: {key} not in {refs:?}"
            ),
            None => assert!(refs.is_empty(), "{text} has no key here but refs {refs:?}"),
        }
    }
}

// --- parsing ---

#[test]
fn two_roads_joined_by_and_are_a_crossing() {
    assert_eq!(
        parse_crossing("Heater Rd and NH Route 120"),
        Some(("Heater Rd".into(), "NH Route 120".into()))
    );
    assert_eq!(
        parse_crossing("Poverty Lane and Main St"),
        Some(("Poverty Lane".into(), "Main St".into()))
    );
    assert_eq!(
        parse_crossing("Glen Rd and Miracle Mile"),
        Some(("Glen Rd".into(), "Miracle Mile".into()))
    );
}

#[test]
fn a_name_that_is_not_two_roads_is_not_a_crossing() {
    for name in [
        "Main St",
        "I-89 at Exits 19 and 20",
        "Plainfield Rd and I-89 southbound near Exit 20",
    ] {
        assert_eq!(parse_crossing(name), None, "{name}");
    }
}

fn spot(name: &str) -> Option<Vec<String>> {
    let known = ["mechanic st", "plainfield rd"];
    parse_spot(
        name,
        |text| {
            known.contains(&road_key(text, &no_roads()).as_str())
                || route_key(text, &no_roads()).is_some()
        },
        |text| road_key(text, &no_roads()),
    )
}

#[test]
fn a_spot_naming_two_roads_gives_both() {
    assert_eq!(
        spot("I-89 near Mechanic St").unwrap(),
        ["I-89", "Mechanic St"]
    );
    assert_eq!(
        spot("I-89 at NH Route 120 interchange").unwrap(),
        ["I-89", "NH Route 120"]
    );
    assert_eq!(
        spot("Plainfield Rd and I-89 southbound near Exit 20").unwrap(),
        ["Plainfield Rd", "I-89"]
    );
}

#[test]
fn a_spot_naming_one_road_and_an_exit_gives_the_road() {
    assert_eq!(
        spot("I-89 northbound on-ramp at Exit 18").unwrap(),
        ["I-89"]
    );
    assert_eq!(spot("Example Storage near I-89 Exit 16").unwrap(), ["I-89"]);
}

#[test]
fn a_spot_with_no_road_gives_nothing() {
    assert_eq!(spot("Example Walking Bridge over Example Creek"), None);
}

// --- totals ---

#[test]
fn a_road_totals_its_own_pin_plus_every_crossing_on_it() {
    let result = totals(vec![
        road("Alpha Rd", 10),
        road("Beta St", 5),
        road("Alpha Rd and Beta St", 7),
    ]);
    assert_eq!(total_of(&result, "Alpha Rd"), 17);
    assert_eq!(total_of(&result, "Beta St"), 12);
}

#[test]
fn a_crossing_counts_on_both_of_its_roads() {
    let result = totals(vec![road("Alpha Rd and Beta St", 7)]);
    assert_eq!(result, [pair("Alpha Rd", 7), pair("Beta St", 7)]);
}

#[test]
fn the_places_listed_on_a_road_add_to_its_number() {
    let result = totals(vec![
        road("Alpha Rd", 10),
        listed_on("Alpha Rd", "Example Market", 4),
    ]);
    assert_eq!(result, [pair("Alpha Rd", 14)]);
}

#[test]
fn a_place_listed_on_a_road_has_no_roads_of_its_own() {
    let mut places = vec![
        road("Alpha Rd", 10),
        listed_on("Alpha Rd", "Example Market", 4),
    ];
    assign(&mut places);
    assert_eq!(places[1].address.roads, Vec::<String>::new());
    assert_eq!(places[0].address.roads, ["alpha-rd"]);
}

#[test]
fn a_place_not_listed_on_a_street_is_on_no_road() {
    let mut places = vec![road("Alpha Rd", 1), row("Example Market", "place", 9)];
    assign(&mut places);
    assert_eq!(places[1].address.roads, Vec::<String>::new());
}

#[test]
fn a_road_with_no_own_pin_is_known_from_its_crossings_and_has_no_pin() {
    let mut places = vec![
        road("Side St and Alpha Rd", 4),
        road("Other Ln and Side St", 9),
    ];
    let roads = assign(&mut places);
    let side = roads.iter().find(|r| r.name == "Side St").unwrap();
    assert_eq!(side.pin, None);
    assert_eq!(side.id, "side-st");
    assert_eq!(places[0].address.roads, ["side-st", "alpha-rd"]);
}

#[test]
fn a_road_with_its_own_pin_shows_on_that_pin() {
    let mut places = vec![road("Alpha Rd", 1), road("Alpha Rd and Beta St", 7)];
    let roads = assign(&mut places);
    let alpha = roads.iter().find(|r| r.name == "Alpha Rd").unwrap();
    assert_eq!(alpha.pin.as_deref(), Some("alpha-rd"));
}

#[test]
fn roads_come_out_in_id_order_and_total_busiest_first() {
    let mut places = vec![
        road("Small St", 3),
        road("Big St", 30),
        road("Alpha Rd and Small St", 50),
    ];
    let roads = assign(&mut places);
    let ids: Vec<&str> = roads.iter().map(|r| r.id.as_str()).collect();
    assert_eq!(ids, ["alpha-rd", "big-st", "small-st"]);
    assert_eq!(
        totals(places),
        [
            pair("Small St", 53),
            pair("Alpha Rd", 50),
            pair("Big St", 30)
        ]
    );
}

#[test]
fn a_highway_mostly_at_its_exits_ranks_below_a_busier_street() {
    let result = totals(vec![
        road("I-89", 79),
        road("I-89 southbound near Exit 18", 500),
        road("I-89 near Mechanic St", 300),
        road("Mechanic St", 700),
    ]);
    assert_eq!(result, [pair("Mechanic St", 1000), pair("I-89", 879)]);
}

#[test]
fn a_pin_with_no_entries_is_on_no_road() {
    let mut places = vec![
        road("Alpha Rd", 0),
        road("Beta St", 5),
        road("Alpha Rd and Beta St", 0),
    ];
    let roads = assign(&mut places);
    let names: Vec<&str> = roads.iter().map(|r| r.name.as_str()).collect();
    assert_eq!(names, ["Beta St"]);
    assert_eq!(places[0].address.roads, Vec::<String>::new());
}

#[test]
fn spellings_of_one_route_are_one_road() {
    let result = totals(vec![
        road("NH Route 120", 149),
        road("Heater Rd and NH Route 120", 114),
        road("Alta Blvd and Route 120", 79),
    ]);
    assert_eq!(total_of(&result, "NH Route 120"), 342);
    assert_eq!(result.iter().filter(|(n, _)| n.contains("120")).count(), 1);
}

#[test]
fn a_spot_naming_two_roads_counts_toward_both() {
    let result = totals(vec![
        road("I-89", 5),
        road("Mechanic St", 20),
        road("I-89 near Mechanic St", 66),
    ]);
    assert_eq!(total_of(&result, "I-89"), 71);
    assert_eq!(total_of(&result, "Mechanic St"), 86);
}

#[test]
fn a_highway_and_a_route_are_counted_by_number_however_spelled() {
    let result = totals(vec![
        road("Interstate 89", 5),
        road("Route 120", 149),
        road("I-89 at NH Route 120 interchange", 46),
    ]);
    assert_eq!(total_of(&result, "Interstate 89"), 51);
    assert_eq!(total_of(&result, "Route 120"), 195);
    assert_eq!(result.len(), 2);
}

#[test]
fn a_spot_with_an_exit_counts_toward_the_one_road_it_names() {
    let result = totals(vec![
        road("I-89", 5),
        road("I-89 southbound near Exit 17", 14),
        road("I-89 northbound on-ramp at Exit 17", 3),
    ]);
    assert_eq!(result, [pair("I-89", 22)]);
}

#[test]
fn a_road_named_lane_and_a_left_lane_on_a_highway() {
    let result = totals(vec![
        road("Main St", 4),
        road("Poverty Lane and Main St", 9),
        road("I-89", 1),
        road("I-89 southbound left lane near Exit 17", 3),
    ]);
    assert_eq!(total_of(&result, "Main St"), 13);
    assert_eq!(total_of(&result, "I-89"), 4);
}

#[test]
fn a_bare_route_4_joins_us_route_4() {
    let result = totals(vec![
        road("US Route 4", 10),
        road("Route 4", 5),
        road("Oak St and Route 4", 2),
    ]);
    assert_eq!(total_of(&result, "US Route 4"), 17);
    assert_eq!(result.len(), 2);
}

#[test]
fn a_spot_on_a_highway_at_its_exit_counts_as_a_point_on_it() {
    for name in [
        "I-89 northbound just before exit 20",
        "I-89 southbound just south of Exit 20",
        "I-89 southbound left turn at Exit 20",
        "I-89 southbound lane near Exit 20",
    ] {
        let result = totals(vec![road("I-89", 5), road(name, 2)]);
        assert_eq!(result, [pair("I-89", 7)], "{name}");
    }
}

#[test]
fn i_89_south_and_route_120_north_join_their_routes() {
    let result = totals(vec![
        road("I-89", 79),
        road("I-89 South", 2),
        road("NH Route 120", 149),
        road("Route 120 North", 1),
    ]);
    assert_eq!(result, [pair("NH Route 120", 150), pair("I-89", 81)]);
}

#[test]
fn a_house_number_range_on_a_street_counts_toward_that_street() {
    let result = totals(vec![
        road("Village Ln", 8),
        road("Between 14 and 17 Village Ln", 3),
    ]);
    assert_eq!(result, [pair("Village Ln", 11)]);
}

#[test]
fn a_name_with_no_road_in_it_is_a_road_of_its_own() {
    let result = totals(vec![road("Example Walking Bridge over Example Creek", 2)]);
    assert_eq!(
        result,
        [pair("Example Walking Bridge over Example Creek", 2)]
    );
}

#[test]
fn the_places_listed_on_a_pin_weigh_in_when_two_pins_share_a_name() {
    // Both pins are one road. "Alpha Rd" is 3 plus the 2 listed on it, which beats 4.
    let mut second = road("ALPHA RD", 4);
    second.address.id = "alpha-rd--2".into();
    let mut places = vec![
        road("Alpha Rd", 3),
        second,
        listed_on("Alpha Rd", "Example Market", 2),
    ];
    let roads = assign(&mut places);
    assert_eq!(roads.len(), 1);
    assert_eq!(roads[0].name, "Alpha Rd");
    assert_eq!(roads[0].pin.as_deref(), Some("alpha-rd"));
}

#[test]
fn keys_that_slug_alike_get_a_number_after_two_hyphens() {
    let keys = ["main st".to_owned(), "main-st".to_owned()];
    let ids = road_ids(keys.iter());
    let mut got: Vec<&String> = ids.values().collect();
    got.sort();
    assert_eq!(got, ["main-st", "main-st--2"]);
}
