import { featureFilter } from '@maplibre/maplibre-gl-style-spec'
import { describe, expect, it } from 'vitest'
import { streetFilter } from '@/lib/police-map/streets'

// The style spec's vector tile size.
const EXTENT = 8192
const ZOOM = 14

// Whether the map lights a road the tiles name "South Main Street" along these points.
function isLit(line: [number, number][]): boolean {
  const world = 2 ** ZOOM
  const inWorld = line.map(([lng, lat]) => {
    const phi = (lat * Math.PI) / 180
    const x = ((lng + 180) / 360) * world
    const y = ((1 - Math.log(Math.tan(phi) + 1 / Math.cos(phi)) / Math.PI) / 2) * world
    return { x, y }
  })
  const tile = { z: ZOOM, x: Math.floor(inWorld[0]!.x), y: Math.floor(inWorld[0]!.y) }
  const geometry = [
    inWorld.map(({ x, y }) => ({
      x: Math.round((x - tile.x) * EXTENT),
      y: Math.round((y - tile.y) * EXTENT),
    })),
  ]
  const filter = featureFilter(streetFilter(['South Main Street']) as never, 'filter')
  const feature = { type: 2 as const, properties: { name: 'South Main Street' }, geometry }
  return filter.filter({ zoom: ZOOM }, feature as never, tile as never)
}

describe('the lit street', () => {
  // Points from OpenStreetMap.
  it('is lit in West Lebanon, where it is also NH 12A', () => {
    expect(
      isLit([
        [-72.31066, 43.64366],
        [-72.31597, 43.63602],
      ]),
    ).toBe(true)
  })

  it('is not lit in White River Junction, across the river in Vermont', () => {
    expect(
      isLit([
        [-72.31869, 43.64858],
        [-72.31883, 43.64765],
      ]),
    ).toBe(false)
    expect(
      isLit([
        [-72.32009, 43.6412],
        [-72.31883, 43.64765],
      ]),
    ).toBe(false)
  })
})
