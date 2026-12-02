import { describe, expect, it } from 'vitest'
import { decodeActivity, type RoadInfo } from '@/lib/police-views/activity'
import { cardGroupOf, filteredAddresses, tally } from '@/lib/police-views/counts'
import { DEFAULT_FILTERS, readQuery, withRoadsKind, writeQuery } from '@/lib/police-views/filters'
import { buildRoads } from '@/lib/police-views/roads'
import { roadEntries, selectEntries } from '@/lib/police-views/select'
import type { Address } from '@/lib/types'
import { activityFile, address, type FixtureEntry } from './police-views-fixture'

// Which roads a pin counts toward comes from the export, so these tests give it by hand. The
// rule that decides it is tested in tools/report-gen/src/roads_tests.rs.
const idOf = (name: string) => name.toLowerCase().replaceAll(' ', '-')
const road = (name: string, count: number, roads: string[] = [idOf(name)]): Address =>
  address(idOf(name), {
    kind: 'road',
    normalized_address: name,
    raw_address: name,
    count,
    roads,
  })
const info = (name: string, pin: string | null = idOf(name)): RoadInfo => ({
  id: idOf(name),
  name,
  pin,
})
const crossing = (name: string, count: number, ...roads: string[]) =>
  road(name, count, roads.map(idOf))

function roadsOf(addresses: Address[], roads: RoadInfo[]) {
  return buildRoads(addresses, new Map(), roads)
}
const pick = (roads: ReturnType<typeof roadsOf>, name: string) =>
  roads.find((r) => r.name === name)!

describe('buildRoads', () => {
  const ALPHA = info('Alpha Rd')
  const BETA = info('Beta St')

  it('totals a road as its own pin plus every crossing on it', () => {
    const roads = roadsOf(
      [
        road('Alpha Rd', 10),
        road('Beta St', 5),
        crossing('Alpha Rd and Beta St', 7, 'Alpha Rd', 'Beta St'),
      ],
      [ALPHA, BETA],
    )

    expect(pick(roads, 'Alpha Rd').total).toBe(17)
    expect(pick(roads, 'Beta St').total).toBe(12)
  })

  it('counts a crossing on both of its roads', () => {
    const roads = roadsOf(
      [crossing('Alpha Rd and Beta St', 7, 'Alpha Rd', 'Beta St')],
      [info('Alpha Rd', null), info('Beta St', null)],
    )

    expect(roads.map((r) => [r.name, r.total])).toEqual([
      ['Alpha Rd', 7],
      ['Beta St', 7],
    ])
  })

  it("adds the places listed on a road to the road's number, as the map does", () => {
    const listed = address('example-market', {
      count: 4,
      street_id: 'alpha-rd',
      hidden: true,
    })

    const roads = roadsOf([road('Alpha Rd', 10), listed], [ALPHA])

    expect(roads.map((r) => [r.name, r.total])).toEqual([['Alpha Rd', 14]])
  })

  it('shows a road with no pin of its own on its busiest pin', () => {
    const side = info('Side St', null)
    const roads = roadsOf(
      [
        crossing('Side St and Alpha Rd', 4, 'Side St', 'Alpha Rd'),
        crossing('Other Ln and Side St', 9, 'Other Ln', 'Side St'),
      ],
      [side, info('Alpha Rd', null), info('Other Ln', null)],
    )

    expect(pick(roads, 'Side St').total).toBe(13)
    expect(pick(roads, 'Side St').showId).toBe('other-ln-and-side-st')
  })

  it('shows a road with its own pin on that pin, whatever its crossings', () => {
    const roads = roadsOf(
      [road('Alpha Rd', 1), crossing('Alpha Rd and Beta St', 7, 'Alpha Rd', 'Beta St')],
      [ALPHA, BETA],
    )

    expect(pick(roads, 'Alpha Rd').showId).toBe('alpha-rd')
  })

  it("shows the busiest pin when the road's own pin has nothing kept", () => {
    const roads = roadsOf(
      [road('Alpha Rd', 0), crossing('Alpha Rd and Beta St', 7, 'Alpha Rd', 'Beta St')],
      [ALPHA, BETA],
    )

    expect(pick(roads, 'Alpha Rd').showId).toBe('alpha-rd-and-beta-st')
  })

  it('lists roads in the order of the number each card shows', () => {
    const roads = roadsOf(
      [
        road('Small St', 3),
        road('Big St', 30),
        crossing('Alpha Rd and Small St', 50, 'Alpha Rd', 'Small St'),
      ],
      [info('Small St'), info('Big St'), info('Alpha Rd', null)],
    )

    expect(roads.map((r) => [r.name, r.total])).toEqual([
      ['Small St', 53],
      ['Alpha Rd', 50],
      ['Big St', 30],
    ])
  })

  it('leaves out a road with nothing kept', () => {
    const roads = roadsOf(
      [
        road('Alpha Rd', 0),
        road('Beta St', 5),
        crossing('Alpha Rd and Beta St', 0, 'Alpha Rd', 'Beta St'),
      ],
      [ALPHA, BETA],
    )

    expect(roads.map((r) => r.name)).toEqual(['Beta St'])
  })

  it('ignores a pin whose roads the table does not list', () => {
    const roads = roadsOf([road('Alpha Rd', 3, ['gone'])], [ALPHA])

    expect(roads).toEqual([])
  })

  it('adds the weeks of the pins on a road', () => {
    const addresses = [
      road('Alpha Rd', 3),
      crossing('Alpha Rd and Beta St', 2, 'Alpha Rd', 'Beta St'),
    ]

    const roads = buildRoads(
      addresses,
      new Map([
        [0, [1, 2, 0]],
        [1, [0, 1, 1]],
      ]),
      [ALPHA, BETA],
    )

    expect(pick(roads, 'Alpha Rd').weeks).toEqual([1, 3, 1])
    expect(pick(roads, 'Beta St').weeks).toEqual([0, 1, 1])
  })
})

describe('road counts under the filters', () => {
  const ADDRESSES = [
    road('Alpha Rd', 0),
    crossing('Alpha Rd and Beta St', 0, 'Alpha Rd', 'Beta St'),
  ]
  const ROADS = [info('Alpha Rd'), info('Beta St', null)]
  const entries: FixtureEntry[] = [
    { pin: 'alpha-rd', day: 1, hour: 10 },
    { pin: 'alpha-rd', day: 1, hour: 22 },
    { pin: 'alpha-rd-and-beta-st', day: 2, hour: 23 },
  ]

  function totals(filters: Partial<typeof DEFAULT_FILTERS>) {
    const activity = decodeActivity(
      activityFile(
        ADDRESSES.map((a) => a.id),
        entries,
        ROADS,
      ),
      ADDRESSES,
    )
    const kept = selectEntries(activity, { ...DEFAULT_FILTERS, ...filters }, 'all')
    const shown = filteredAddresses(ADDRESSES, activity, kept)
    const cards = tally(activity, kept, cardGroupOf(activity, shown))
    const roads = buildRoads(shown, new Map([...cards].map(([pin, t]) => [pin, t.weeks])), ROADS)
    return roads.map((r) => [r.name, r.total])
  }

  it('counts every entry with no filter', () => {
    expect(totals({})).toEqual([
      ['Alpha Rd', 3],
      ['Beta St', 1],
    ])
  })

  it('counts only the entries the filters keep', () => {
    expect(totals({ time: 'night' })).toEqual([
      ['Alpha Rd', 2],
      ['Beta St', 1],
    ])
    expect(totals({ time: 'day' })).toEqual([['Alpha Rd', 1]])
  })

  it('leaves a crash in a lot out of the road totals under Traffic, at a listed place or a pinned one', () => {
    const listed = address('listed-lot', { hidden: true, street_id: 'alpha-rd' })
    const pinned = address('pinned-lot')
    const pins = [ADDRESSES[0], listed, pinned]
    const activity = decodeActivity(
      activityFile(
        pins.map((a) => a.id),
        [
          { pin: 'alpha-rd', day: 1, category: 'traffic' },
          { pin: 'listed-lot', day: 1, category: 'premises', traffic: true },
          { pin: 'pinned-lot', day: 1, category: 'premises', traffic: true },
        ],
        ROADS,
      ),
      pins,
    )
    const filters = { ...DEFAULT_FILTERS, kind: 'traffic' as const }
    const kept = selectEntries(activity, filters, 'all')
    const onRoads = roadEntries(activity, pins, kept, filters)
    const roads = buildRoads(filteredAddresses(pins, activity, onRoads), new Map(), ROADS)

    expect(Array.from(kept)).toEqual([1, 1, 1])
    expect(Array.from(onRoads)).toEqual([1, 0, 0])
    expect(roads.map((r) => [r.name, r.total])).toEqual([['Alpha Rd', 1]])
  })

  it('keeps every entry on the Roads tab when the kind is not Traffic', () => {
    const activity = decodeActivity(
      activityFile(['alpha-rd'], [{ pin: 'alpha-rd', day: 1 }], ROADS),
      [ADDRESSES[0]],
    )
    const kept = selectEntries(activity, DEFAULT_FILTERS, 'all')

    expect(roadEntries(activity, [ADDRESSES[0]], kept, DEFAULT_FILTERS)).toBe(kept)
  })
})

describe('the roads URL', () => {
  it('carries the view and the filters, and reads them back', () => {
    const filters = { ...DEFAULT_FILTERS, time: 'night' as const }
    const query = writeQuery('roads', filters)

    expect(query).toBe('?view=roads&time=night')
    expect(readQuery(query)).toEqual({ view: 'roads', filters })
  })

  it('still opens a link from when Roads had a Crossings mode', () => {
    expect(readQuery('?view=roads&mode=crossings')).toEqual({
      view: 'roads',
      filters: DEFAULT_FILTERS,
    })
  })
})

describe('the kind on the Roads tab', () => {
  it('rewrites the kind only for the Roads view, so Places keeps the one in the link', () => {
    const filters = { ...DEFAULT_FILTERS, kind: 'alarms' as const }

    expect(withRoadsKind('roads', filters).kind).toBe('all')
    expect(withRoadsKind('places', filters).kind).toBe('alarms')
  })

  it.each(['place', 'alarms', 'checks', 'paperwork'] as const)(
    'opens a link with kind %s on all activity',
    (kind) => {
      expect(withRoadsKind('roads', { ...DEFAULT_FILTERS, kind }).kind).toBe('all')
    },
  )

  it('keeps all activity and traffic, and leaves the other tabs alone', () => {
    expect(withRoadsKind('roads', { ...DEFAULT_FILTERS, kind: 'traffic' }).kind).toBe('traffic')
    expect(withRoadsKind('places', { ...DEFAULT_FILTERS, kind: 'alarms' }).kind).toBe('alarms')
  })
})
