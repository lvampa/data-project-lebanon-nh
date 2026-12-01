import { describe, expect, it } from 'vitest'
import { getElectionsData } from '@/lib/elections'
import {
  centroid,
  cityTotals,
  isCounted,
  rampColor,
  shading,
  wardRates,
} from '@/lib/elections/turnout'
import { growthSince, niceStep, popFor, signed } from '@/lib/elections/population'

const data = getElectionsData()
const counted = data.elections.filter(isCounted)
const missing = data.elections.filter((e) => !isCounted(e))

describe('the elections data', () => {
  it('has 24 elections with counts and 3 with none, by date', () => {
    expect([counted.length, missing.length]).toEqual([24, 3])
    const dates = data.elections.map((e) => e.date)
    expect(dates).toEqual([...dates].sort())
  })

  it('gives every counted election three wards that never have more ballots than names', () => {
    for (const election of counted) {
      expect(election.wards).toHaveLength(3)
      for (const ward of election.wards) expect(ward.ballots).toBeLessThanOrEqual(ward.checklist)
    }
  })

  it('says why each election with no counts has none', () => {
    expect(missing.map((e) => e.date)).toEqual(['2016-02-09', '2024-01-23', '2024-09-10'])
    for (const election of missing) expect(election.missing).toMatch(/results sheet/)
  })

  it('sums the three wards of a March city election to the citywide count', () => {
    const byYear = new Map(
      counted.filter((e) => e.kind === 'city').map((e) => [e.date.slice(0, 4), e]),
    )
    const checklist = Object.fromEntries(
      [...byYear].map(([year, e]) => [year, cityTotals(e).checklist]),
    )
    expect(checklist).toMatchObject({
      2015: 8688,
      2017: 10687,
      2020: 9936,
      2024: 8993,
      2026: 10142,
    })
    expect(byYear.size).toBe(12)
  })

  it('marks the 2024 and 2026 September results as preliminary', () => {
    const prelim = counted.filter((e) => e.preliminary).map((e) => e.date)
    expect(prelim).toEqual(['2024-03-12', '2024-11-05', '2026-09-08'])
  })

  it('draws three ward outlines that close', () => {
    for (const id of ['1', '2', '3'] as const) {
      const ring = data.wards[id]
      expect(ring.length).toBeGreaterThan(10)
      expect(ring[0]).toEqual(ring.at(-1))
    }
  })
})

describe('turnout', () => {
  const nov2026 = counted.find((e) => e.date === '2026-11-03')!

  it('is ballots over the checklist, per ward and citywide', () => {
    expect(wardRates(nov2026)[0]).toBeCloseTo(2087 / 3043, 6)
    const city = cityTotals(nov2026)
    expect(city.ballots).toBe(2087 + 2248 + 2232)
    expect(city.rate).toBeCloseTo(city.ballots / city.checklist, 6)
  })

  it('fits the scale to whole points around the wards, or spans 0 to 100%', () => {
    const fit = shading(nov2026, 'fit')
    expect(fit.lo).toBeLessThan(Math.min(...fit.rates))
    expect(fit.hi).toBeGreaterThan(Math.max(...fit.rates))
    expect(Math.min(...fit.t)).toBeGreaterThanOrEqual(0)
    expect(Math.max(...fit.t)).toBeLessThanOrEqual(1)
    const fixed = shading(nov2026, 'fixed')
    expect([fixed.lo, fixed.hi]).toEqual([0, 1])
    expect(fixed.t[0]).toBeCloseTo(fixed.rates[0], 6)
  })

  it('runs the ramp from the lightest to the darkest blue', () => {
    expect(rampColor(0)).toBe('rgb(227,236,247)')
    expect(rampColor(1)).toBe('rgb(20,51,94)')
  })

  it('finds a ring center inside the ring', () => {
    const [lng, lat] = centroid(data.wards['1'])
    const lngs = data.wards['1'].map((p) => p[0])
    const lats = data.wards['1'].map((p) => p[1])
    expect(lng).toBeGreaterThan(Math.min(...lngs))
    expect(lng).toBeLessThan(Math.max(...lngs))
    expect(lat).toBeGreaterThan(Math.min(...lats))
    expect(lat).toBeLessThan(Math.max(...lats))
  })
})

describe('population', () => {
  const lebanon = popFor(data.population, 'Lebanon')

  it('has 2010 to 2025 for the five places', () => {
    expect(data.population.years).toHaveLength(16)
    expect(data.population.places.map((p) => p.name)).toEqual([
      'Lebanon',
      'Grafton County',
      'New Hampshire',
      'Hanover',
      'Claremont',
    ])
    for (const place of data.population.places) expect(place.values).toHaveLength(16)
    expect(lebanon[0]).toBe(13154)
    expect(lebanon.at(-1)).toBe(15481)
  })

  it('indexes growth to the chosen year, which starts at zero', () => {
    const since2020 = growthSince(lebanon, data.population.years.indexOf(2020))
    expect(since2020).toHaveLength(6)
    expect(since2020[0]).toBe(0)
    expect(since2020.at(-1)).toBeCloseTo((15481 / 14309 - 1) * 100, 6)
  })

  it('picks tick steps and signs numbers', () => {
    expect(niceStep(12)).toBe(2)
    expect(signed(8.24)).toBe('+8.2')
    expect(signed(-3)).toBe('−3.0')
  })
})
