'use client'
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { MapControls } from '@project/ui/components/map/MapControls'
import { MapErrorState } from '@project/ui/components/map/MapErrorState'
import { MapLoadingState } from '@project/ui/components/map/MapLoadingState'
import { LEBANON_CENTER, LEBANON_ZOOM } from '@project/ui/lib/constants'
import { RAMP, centroid, shading } from '@/lib/elections/turnout'
import type { CountedElection, ElectionsFile, WardId } from '@/lib/elections/types'
import { percent } from '@/lib/format'

interface Props {
  wards: ElectionsFile['wards']
  election: CountedElection
  onHover: (ward: number | null) => void
}

type Status = 'loading' | 'ready' | 'error'
const WARDS: WardId[] = ['1', '2', '3']

function wardCollection(wards: Props['wards'], election: CountedElection) {
  const { rates, t } = shading(election)
  return {
    type: 'FeatureCollection' as const,
    features: WARDS.map((id, i) => ({
      type: 'Feature' as const,
      id: Number(id),
      properties: { ward: Number(id), rate: rates[i], t: t[i] },
      geometry: { type: 'Polygon' as const, coordinates: [wards[id]] },
    })),
  }
}

// Each ward shaded by turnout on the police map's basemap. The shading sits under the basemap's
// labels, so street names stay readable.
export function WardMap({ wards, election, onHover }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const labelsRef = useRef<Record<string, HTMLDivElement>>({})
  const hoveredRef = useRef<number | null>(null)
  const onHoverRef = useRef(onHover)
  // What the map starts with. Later elections go into its source in place.
  const startRef = useRef({ wards, election })
  const [status, setStatus] = useState<Status>('loading')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    onHoverRef.current = onHover
  })

  useEffect(() => {
    if (!containerRef.current) return
    const { wards: ringsAtStart, election: first } = startRef.current

    // MapLibre 6 finds its worker next to its own script, which breaks once Next bundles it.
    maplibregl.setWorkerUrl(
      new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).href,
    )

    setStatus('loading')
    const points = WARDS.flatMap((id) => ringsAtStart[id])
    const lngs = points.map((p) => p[0])
    const lats = points.map((p) => p[1])
    const map = new maplibregl.Map({
      container: containerRef.current,
      style:
        process.env.NEXT_PUBLIC_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron',
      center: LEBANON_CENTER,
      zoom: LEBANON_ZOOM,
      bounds: [
        [Math.min(...lngs), Math.min(...lats)],
        [Math.max(...lngs), Math.max(...lats)],
      ],
      fitBoundsOptions: { padding: 30 },
    })
    mapRef.current = map

    map.on('error', (event) => {
      // eslint-disable-next-line no-console -- MapLibre stops logging once a listener is attached, so a failed map or tile would leave no trace.
      console.error(event.error)
      if (!map.loaded()) setStatus((current) => (current === 'ready' ? current : 'error'))
    })

    map.on('load', () => {
      const firstSymbol = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
      map.addSource('wards', {
        type: 'geojson',
        data: wardCollection(ringsAtStart, first),
      })
      const stops = RAMP.flatMap((color, i) => [i / (RAMP.length - 1), color])
      // Color and opacity both rise with turnout: a low-turnout ward is pale and lets the map
      // through, and a high-turnout ward is deep blue.
      map.addLayer(
        {
          id: 'ward-fill',
          type: 'fill',
          source: 'wards',
          paint: {
            'fill-color': ['interpolate', ['linear'], ['get', 't'], ...stops],
            'fill-opacity': ['interpolate', ['linear'], ['get', 't'], 0, 0.3, 1, 0.82],
          },
        },
        firstSymbol,
      )
      map.addLayer({
        id: 'ward-line',
        type: 'line',
        source: 'wards',
        paint: {
          'line-color': '#14335e',
          'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 3.5, 1.5],
        },
      })

      for (const id of WARDS) {
        const label = document.createElement('div')
        label.className =
          'pointer-events-none rounded-lg bg-card px-2.5 py-1 text-center leading-tight text-foreground shadow-md'
        labelsRef.current[id] = label
        new maplibregl.Marker({ element: label }).setLngLat(centroid(ringsAtStart[id])).addTo(map)
      }

      const setHover = (id: number | null) => {
        if (hoveredRef.current !== null) {
          map.setFeatureState({ source: 'wards', id: hoveredRef.current }, { hover: false })
        }
        hoveredRef.current = id
        if (id !== null) map.setFeatureState({ source: 'wards', id }, { hover: true })
        map.getCanvas().style.cursor = id !== null ? 'pointer' : ''
        onHoverRef.current(id)
      }
      map.on('mousemove', 'ward-fill', (event) => {
        const id = event.features?.[0]?.id
        setHover(typeof id === 'number' ? id : null)
      })
      map.on('mouseleave', 'ward-fill', () => setHover(null))
      // A phone has no hover, so a tap marks the ward and its table row.
      map.on('click', 'ward-fill', (event) => {
        const id = event.features?.[0]?.id
        if (typeof id === 'number') setHover(id)
      })
      setStatus('ready')
    })

    return () => {
      mapRef.current = null
      labelsRef.current = {}
      map.remove()
    }
  }, [attempt])

  // A new election goes into the source, and each ward's label follows.
  useEffect(() => {
    const map = mapRef.current
    if (!map || status !== 'ready') return
    ;(map.getSource('wards') as maplibregl.GeoJSONSource | undefined)?.setData(
      wardCollection(wards, election),
    )
    const { rates } = shading(election)
    WARDS.forEach((id, i) => {
      const label = labelsRef.current[id]
      if (!label) return
      label.replaceChildren()
      const small = document.createElement('small')
      small.className = 'block text-xs font-medium text-muted-foreground'
      small.textContent = `Ward ${id}`
      const rate = document.createElement('b')
      rate.className = 'text-base font-bold'
      rate.textContent = percent(rates[i])
      label.append(small, rate)
    })
  }, [wards, election, status])

  return (
    <div className="relative h-full w-full">
      {/* Sized by height, not inset: MapLibre's unlayered .maplibregl-map sets position: relative,
          which beats Tailwind's layered absolute and would collapse the map to no height. */}
      <div
        ref={containerRef}
        role="img"
        aria-label="Map of Lebanon's three wards shaded by turnout"
        className="h-full w-full"
      />
      {status === 'loading' && (
        <div className="absolute inset-0">
          <MapLoadingState progress="Loading the map" />
        </div>
      )}
      {status === 'error' && (
        <div className="absolute inset-0">
          <MapErrorState
            title="The map did not load"
            message="The map tiles could not be reached. Check your connection and try again."
            onRetry={() => setAttempt((n) => n + 1)}
          />
        </div>
      )}
      {status === 'ready' && (
        <div className="absolute right-3.5 top-3.5">
          <MapControls
            onZoomIn={() => mapRef.current?.zoomIn()}
            onZoomOut={() => mapRef.current?.zoomOut()}
            onRecenter={() => mapRef.current?.flyTo({ center: LEBANON_CENTER, zoom: LEBANON_ZOOM })}
          />
        </div>
      )}
    </div>
  )
}
