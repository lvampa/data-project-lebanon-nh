import { StrictMode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PoliceViews } from '@/components/police-views/police-views'
import activity from '../sample-data/activity.json'
import addresses from '../sample-data/addresses.json'
import stats from '../sample-data/stats.json'
import type { Address, StatsData } from '@/lib/types'

const camera = vi.hoisted(() => ({ opened: [] as unknown[] }))

vi.mock('maplibre-gl', () => {
  class Popup {
    setLngLat() {
      return this
    }
    setDOMContent() {
      return this
    }
    addTo() {
      return this
    }
    remove() {}
  }
  class Map {
    constructor(options: unknown) {
      camera.opened.push(options)
    }
    on() {}
    remove() {}
  }
  return { setWorkerUrl: () => {}, Map, Popup, Marker: class {} }
})

const ready = <T,>(data: T) => ({ status: 'ready' as const, data, reload: () => {} })

describe('Show on the map', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    window.history.replaceState(null, '', '/')
  })

  it.each(['Places', 'Roads'])('opens zoomed in on the place chosen on the %s tab', async (tab) => {
    camera.opened.length = 0
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(activity))),
    )
    render(
      <StrictMode>
        <PoliceViews addresses={ready(addresses as Address[])} stats={ready(stats as StatsData)} />
      </StrictMode>,
    )
    const user = userEvent.setup()

    await user.click(screen.getByRole('tab', { name: tab }))
    const [first] = await screen.findAllByRole('button', { name: /Show on the map/ })
    camera.opened.length = 0
    await user.click(first!)

    const id = window.location.hash.slice(1)
    const chosen = (addresses as Address[]).find((a) => a.id === id)!
    await waitFor(() =>
      expect(camera.opened.at(-1)).toEqual(
        expect.objectContaining({ center: [chosen.lng, chosen.lat], zoom: 16 }),
      ),
    )
  })
})
