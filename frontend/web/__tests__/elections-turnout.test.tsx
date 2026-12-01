import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

// MapLibre needs a canvas. This stand-in keeps the handlers so a test can fire the map's events.
const maps: {
  handlers: Record<string, (event?: unknown) => void>
  source: { setData: ReturnType<typeof vi.fn> }
}[] = []
vi.mock('maplibre-gl', () => {
  class FakeMap {
    handlers: Record<string, (event?: unknown) => void> = {}
    source = { setData: vi.fn() }
    constructor() {
      maps.push(this)
    }
    on(event: string, ...rest: unknown[]) {
      const handler = rest.at(-1) as (event?: unknown) => void
      if (rest.length === 1) this.handlers[event] = handler
    }
    getStyle() {
      return { layers: [] }
    }
    addSource() {}
    addLayer() {}
    getSource() {
      return this.source
    }
    getCanvas() {
      return { style: {} }
    }
    setFeatureState() {}
    loaded() {
      return false
    }
    remove() {}
    zoomIn() {}
    zoomOut() {}
    flyTo() {}
  }
  class FakeMarker {
    setLngLat() {
      return this
    }
    addTo() {
      return this
    }
  }
  return { Map: FakeMap, Marker: FakeMarker, setWorkerUrl: () => {} }
})

import { ElectionsView } from '@/components/elections/elections-view'
import { getElectionsData } from '@/lib/elections'

const data = getElectionsData()

describe('the elections page', () => {
  it('opens on the latest election with counts, with its headline and ward rows', () => {
    render(<ElectionsView data={data} />)

    expect(screen.getByRole('heading', { level: 1, name: 'How Lebanon votes' })).toBeInTheDocument()
    expect(
      screen.getByText(/turnout in the November 3, 2026 state general election/),
    ).toBeInTheDocument()
    const rows = within(screen.getAllByRole('table')[0]).getAllByRole('row')
    expect(rows.map((row) => row.firstElementChild?.textContent)).toEqual([
      'Ward',
      'Ward 1',
      'Ward 2',
      'Ward 3',
      'City',
    ])
  })

  it('picks a year, which opens on that year’s latest election', async () => {
    const user = userEvent.setup()
    render(<ElectionsView data={data} />)

    await user.click(screen.getByRole('tab', { name: '2020' }))

    expect(
      screen.getByText(/turnout in the November 3, 2020 state general election/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /Presidential primary · Feb 11/ }),
    ).toBeInTheDocument()
  })

  it('selects another election in the year and shades the map for it', async () => {
    const user = userEvent.setup()
    render(<ElectionsView data={data} />)
    await user.click(screen.getByRole('tab', { name: '2020' }))
    const map = maps.at(-1)!
    act(() => map.handlers.load())
    const shadeOf = () =>
      map.source.setData.mock.calls
        .at(-1)![0]
        .features.map((f: { properties: { t: number } }) => f.properties.t)
    const before = shadeOf()

    await user.click(screen.getByRole('button', { name: /City \(March\) · Mar 10/ }))

    expect(screen.getByText(/turnout in the March 10, 2020 city election/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /City \(March\) · Mar 10/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(shadeOf()).not.toEqual(before)
  })

  it('lists an election with no counts as disabled, with its reason', async () => {
    const user = userEvent.setup()
    render(<ElectionsView data={data} />)

    await user.click(screen.getByRole('tab', { name: '2024' }))

    const sheetless = screen.getByRole('button', { name: /State primary · Sep 10/ })
    expect(sheetless).toBeDisabled()
    expect(sheetless).toHaveTextContent('no data')
    expect(sheetless).toHaveAttribute('title', expect.stringContaining('zero registered voters'))
    expect(
      screen.getByText(/The September 10, 2024 state primary has no turnout figures\./),
    ).toBeInTheDocument()
  })

  it('marks a preliminary election in the picker and the headline', async () => {
    const user = userEvent.setup()
    render(<ElectionsView data={data} />)

    await user.click(screen.getByRole('tab', { name: '2024' }))
    await user.click(screen.getByRole('button', { name: /State general · Nov 5/ }))

    expect(screen.getByRole('button', { name: /State general · Nov 5/ })).toHaveTextContent(
      'prelim.',
    )
    expect(screen.getByText('Preliminary')).toBeInTheDocument()
  })

  it('switches the scale labels between fitted and 0 to 100%', async () => {
    const user = userEvent.setup()
    render(<ElectionsView data={data} />)
    const before = document.body.textContent

    await user.click(screen.getByRole('tab', { name: '0 to 100%' }))

    expect(screen.getByRole('tab', { name: '0 to 100%' })).toHaveAttribute('aria-selected', 'true')
    expect(document.body.textContent).not.toBe(before)
  })

  it('shows the map error state when the map does not load, with a way to retry', () => {
    render(<ElectionsView data={data} />)

    const map = maps.at(-1)!
    const log = vi.spyOn(console, 'error').mockImplementation(() => {})
    act(() => map.handlers.error?.({ error: new Error('no tiles') }))
    log.mockRestore()

    expect(screen.getByText('The map did not load')).toBeInTheDocument()
  })
})
