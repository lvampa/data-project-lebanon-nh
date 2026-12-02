//! The roads each pin counts toward, and the roads table in activity.json.
//!
//! A pin named for a road, a crossing or a spot on a highway counts toward one road or two:
//! "Heater Rd and NH Route 120" is a crossing, and counts toward both. The frontend adds each
//! kept entry to the roads its pin lists, so a road's total still follows the filters.
//!
//! The passes run in a fixed order, and the later ones read what the earlier ones found, so
//! the order of the pins matters. They come in the order `places.sql` lists them.

use crate::db::PlaceRow;
use regex::Regex;
use serde::Serialize;
use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

/// One road, as the roads table in activity.json lists it.
#[derive(Debug, PartialEq, Serialize)]
pub struct Road {
    /// A slug of the road's key, such as `nh-120` or `main-st`.
    pub id: String,
    /// The spelling of the road's busiest own pin, or the first spelling seen.
    pub name: String,
    /// The pin "Show on the map" opens: the road's own, or null for a road known only from
    /// crossings.
    pub pin: Option<String>,
}

// A route number as the log writes it, so "NH Route 120" and "Route 120" are one road, and so
// are "I-89" and "I-89 South". The text is upper case, with dots dropped and hyphens as
// spaces. The prefixes are the ones in `_ROUTE` in shared/locations/osm.py, and
// shared/locations/tests/route_cases.json holds the names both must read the same way.
static ROUTE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"^(INTERSTATE|NEW HAMPSHIRE ROUTE|STATE ROUTE|STATE RTE|STATE RT|STATE HWY|US ROUTE",
        r"|US HIGHWAY|US HWY|NH ROUTE|NH RTE|NH RT|NH HWY|ROUTE|HIGHWAY|RTE|RT|HWY|US|U S|NH|I)",
        r"\s*(\d{1,3}[A-Z]?)",
        r"(?:\s+(?:NORTH|SOUTH|EAST|WEST|NORTHBOUND|SOUTHBOUND|EASTBOUND|WESTBOUND|NB|SB|EB|WB))?$"
    ))
    .unwrap()
});
const BARE: [&str; 5] = ["ROUTE", "HIGHWAY", "RTE", "RT", "HWY"];

// Words that make a highway description, not a pair of roads: "I-89 at Exits 19 and 20".
static DESCRIBES_A_SPOT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"(?i)\b(exits?|near|at|between|toward|northbound|southbound|eastbound|westbound|nb|sb",
        r"|mile marker|(on|off)[- ]?ramp|ramps?|rest area|weigh station|underpass|median",
        r"|(left|right|breakdown|passing) lane|over)\b"
    ))
    .unwrap()
});
static EXIT_PHRASE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\bexits?\s+\d+[a-z]?(?:\s*(?:and|to|-)\s*\d+[a-z]?)?").unwrap()
});
static NOT_A_ROAD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"(?i)\b((?:north|south|east|west)bound lane|northbound|southbound|eastbound|westbound",
        r"|nb|sb|(on|off)[- ]?ramp|ramps?|rest area|weigh station|underpass|median",
        r"|(left|right|breakdown|passing) lane|left turn|right turn|just",
        r"|(north|south|east|west) of|interchange|mile marker [\d.]+)\b"
    ))
    .unwrap()
});
static BETWEEN_PARTS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\b(?:near|at|between|over|under|toward|before|after|from|with|onto|and)\b|[,()]",
    )
    .unwrap()
});
// Where a name lists the routes it spells out, to say what a bare "Route 4" is.
static NAMES_A_ROUTE_AMONG_OTHERS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)\band\b|\b(?:near|at|between|over|under|toward|before|after|from|with|onto)\b|[,()]",
    )
    .unwrap()
});
// "Between 14 and 17 Village Ln" is on Village Ln, between two house numbers.
static HOUSE_NUMBER_RANGE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)^between\s+\d+[a-z]?\s+and\s+\d+[a-z]?\s+(.+)$").unwrap());

fn collapse_spaces(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn parse_route(name: &str) -> Option<(String, String)> {
    let cleaned = collapse_spaces(&name.to_uppercase().replace('.', "").replace('-', " "));
    let found = ROUTE.captures(&cleaned)?;
    Some((found[1].to_owned(), found[2].to_owned()))
}

/// The route a name spells out in full, "NH 120" for "NH Route 120", or None for a bare
/// "Route 4", which could be a state or a federal road.
fn explicit_route_key(name: &str) -> Option<String> {
    let (prefix, _) = parse_route(name)?;
    if BARE.contains(&prefix.as_str()) {
        return None;
    }
    route_key(name, &HashSet::new())
}

/// "I 89", "US 4" or "NH 120" for a road named by its route number, else None. A bare
/// "Route 4" takes the federal road when the data names only that one, and the state road
/// otherwise. `explicit` is the keys the data names.
fn route_key(name: &str, explicit: &HashSet<String>) -> Option<String> {
    let (prefix, number) = parse_route(name)?;
    if prefix == "I" || prefix == "INTERSTATE" {
        return Some(format!("I {number}"));
    }
    if prefix.starts_with("US") || prefix.starts_with("U S") {
        return Some(format!("US {number}"));
    }
    let federal = format!("US {number}");
    let state = format!("NH {number}");
    if BARE.contains(&prefix.as_str()) && explicit.contains(&federal) && !explicit.contains(&state)
    {
        return Some(federal);
    }
    Some(state)
}

/// What two spellings of one road share: its route number, or its name in lower case.
fn road_key(name: &str, explicit: &HashSet<String>) -> String {
    route_key(name, explicit).unwrap_or_else(|| name.trim().to_lowercase())
}

/// "Heater Rd and NH Route 120" is the crossing of those two roads. Anything that is not
/// exactly two roads joined by "and" is not a crossing by its name.
fn parse_crossing(name: &str) -> Option<(String, String)> {
    let parts: Vec<&str> = name.split(" and ").map(str::trim).collect();
    if parts.len() != 2
        || parts
            .iter()
            .any(|part| part.is_empty() || DESCRIBES_A_SPOT.is_match(part))
    {
        return None;
    }
    Some((parts[0].to_owned(), parts[1].to_owned()))
}

/// The roads a pin named for a spot names. "I-89 near Mechanic St" names two roads, and
/// "I-89 northbound near Exit 17" names one. `is_road` tells a road from a landmark, such as
/// a store. A name that names no road gives None.
fn parse_spot(
    name: &str,
    is_road: impl Fn(&str) -> bool,
    key_of: impl Fn(&str) -> String,
) -> Option<Vec<String>> {
    let without_exit = EXIT_PHRASE.replace_all(name, ",");
    let without_noise = NOT_A_ROAD.replace_all(&without_exit, " ");
    let mut roads: Vec<String> = Vec::new();
    for part in BETWEEN_PARTS.split(&without_noise).map(collapse_spaces) {
        if part.is_empty() || !is_road(&part) {
            continue;
        }
        if !roads.iter().any(|road| key_of(road) == key_of(&part)) {
            roads.push(part);
        }
    }
    (!roads.is_empty()).then_some(roads)
}

/// The routes the pins spell out in full, such as "US 4", which say what a bare "Route 4" is.
fn explicit_routes(names: &[&str]) -> HashSet<String> {
    names
        .iter()
        .flat_map(|name| NAMES_A_ROUTE_AMONG_OTHERS.split(name))
        .filter_map(|part| explicit_route_key(part.trim()))
        .collect()
}

struct Own {
    pin: String,
    n: i64,
}

struct Acc {
    name: String,
    own: Option<Own>,
}

struct Pin {
    index: usize,
    id: String,
    name: String,
    /// The pin's own entries plus those of the places listed on it.
    n: i64,
}

/// The road pins of the year that have entries, in the order they were given.
fn road_pins(places: &[PlaceRow]) -> Vec<Pin> {
    let mut listed_on: HashMap<&str, i64> = HashMap::new();
    for place in places {
        let address = &place.address;
        if let (true, Some(street)) = (address.hidden, address.street_id.as_deref()) {
            *listed_on.entry(street).or_default() += address.count;
        }
    }
    places
        .iter()
        .enumerate()
        .filter_map(|(index, place)| {
            let address = &place.address;
            let n = address.count + listed_on.get(address.id.as_str()).copied().unwrap_or(0);
            (address.kind == "road" && !address.hidden && n > 0).then(|| Pin {
                index,
                id: address.id.clone(),
                name: address
                    .normalized_address
                    .clone()
                    .unwrap_or_else(|| address.raw_address.clone()),
                n,
            })
        })
        .collect()
}

struct Builder<'a> {
    explicit: &'a HashSet<String>,
    roads: HashMap<String, Acc>,
}

impl Builder<'_> {
    fn key_of(&self, name: &str) -> String {
        road_key(name, self.explicit)
    }

    /// The key of the road a name is, adding the road when it is new.
    fn road_for(&mut self, name: &str) -> String {
        let key = self.key_of(name);
        self.roads.entry(key.clone()).or_insert_with(|| Acc {
            name: name.to_owned(),
            own: None,
        });
        key
    }

    fn add_own(&mut self, name: &str, pin: &Pin, rename: bool) -> String {
        let key = self.road_for(name);
        let road = self.roads.get_mut(&key).expect("road_for adds it");
        let known = road.own.as_ref();
        if rename && known.is_none_or(|known| pin.n > known.n) {
            road.name.clone_from(&pin.name);
        }
        let (pin_id, n) = match known {
            // Two pins with one name are one road, shown on the busier.
            Some(known) if rename && known.n >= pin.n => (known.pin.clone(), known.n + pin.n),
            Some(known) => (pin.id.clone(), known.n + pin.n),
            None => (pin.id.clone(), pin.n),
        };
        road.own = Some(Own { pin: pin_id, n });
        key
    }
}

/// Sets `roads` on each road pin, and returns the roads table, in id order.
pub fn assign(places: &mut [PlaceRow]) -> Vec<Road> {
    let pins = road_pins(places);
    let names: Vec<&str> = pins.iter().map(|pin| pin.name.as_str()).collect();
    let explicit = explicit_routes(&names);
    let mut builder = Builder {
        explicit: &explicit,
        roads: HashMap::new(),
    };
    let mut memberships: Vec<Vec<String>> = vec![Vec::new(); pins.len()];

    // Pass one: the roads the plain names give, so a spot can tell a road from a store.
    let mut spots = Vec::new();
    for (at, pin) in pins.iter().enumerate() {
        if DESCRIBES_A_SPOT.is_match(&pin.name) {
            spots.push(at);
        } else if let Some((first, second)) = parse_crossing(&pin.name) {
            builder.road_for(&first);
            builder.road_for(&second);
        } else {
            memberships[at].push(builder.add_own(&pin.name, pin, true));
        }
    }

    for (at, pin) in pins.iter().enumerate() {
        if DESCRIBES_A_SPOT.is_match(&pin.name) {
            continue;
        }
        if let Some((first, second)) = parse_crossing(&pin.name) {
            memberships[at] = vec![builder.road_for(&first), builder.road_for(&second)];
        }
    }

    for at in spots {
        let pin = &pins[at];
        if let Some(found) = HOUSE_NUMBER_RANGE.captures(&pin.name) {
            memberships[at].push(builder.road_for(&found[1]));
            continue;
        }
        let spot = parse_spot(
            &pin.name,
            |text| {
                builder.roads.contains_key(&builder.key_of(text))
                    || route_key(text, &explicit).is_some()
            },
            |text| builder.key_of(text),
        );
        match spot.as_deref() {
            // No road in it: it is a road of its own, as it was named.
            None => memberships[at].push(builder.add_own(&pin.name, pin, false)),
            Some([first, second, ..]) => {
                memberships[at] = vec![builder.road_for(first), builder.road_for(second)];
            }
            Some([only]) => memberships[at].push(builder.road_for(only)),
            Some([]) => unreachable!("parse_spot gives None for no roads"),
        }
    }

    let ids = road_ids(builder.roads.keys());
    for (pin, keys) in pins.iter().zip(&memberships) {
        places[pin.index].address.roads = keys.iter().map(|key| ids[key].clone()).collect();
    }
    let mut roads: Vec<Road> = builder
        .roads
        .into_iter()
        .map(|(key, road)| Road {
            id: ids[&key].clone(),
            name: road.name,
            pin: road.own.map(|own| own.pin),
        })
        .collect();
    roads.sort_by(|a, b| a.id.cmp(&b.id));
    roads
}

/// A slug for each key. Keys that slug alike get a number after "--", which a slug never
/// holds, in the order of the keys. A new key that slugs like an old one can shift those numbers.
fn road_ids<'a>(keys: impl Iterator<Item = &'a String>) -> HashMap<String, String> {
    let mut sorted: Vec<&String> = keys.collect();
    sorted.sort();
    let mut taken: HashMap<String, usize> = HashMap::new();
    let mut ids = HashMap::new();
    for key in sorted {
        let slug = slug_of(key);
        let seen = taken.entry(slug.clone()).or_default();
        *seen += 1;
        let id = if *seen == 1 {
            slug
        } else {
            format!("{slug}--{seen}")
        };
        ids.insert(key.clone(), id);
    }
    ids
}

fn slug_of(key: &str) -> String {
    let mut slug = String::new();
    for c in key.chars() {
        if c.is_ascii_alphanumeric() {
            slug.push(c.to_ascii_lowercase());
        } else if !slug.ends_with('-') {
            slug.push('-');
        }
    }
    let slug = slug.trim_matches('-');
    if slug.is_empty() { "road" } else { slug }.to_owned()
}

#[cfg(test)]
#[path = "roads_tests.rs"]
mod tests;
