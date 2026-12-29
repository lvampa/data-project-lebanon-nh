import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { cloneElement, type ReactElement } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'

// Recharts measures its container, and jsdom has no layout. This stand-in gives the chart a size.
vi.mock('recharts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('recharts')>()),
  ResponsiveContainer: ({
    children,
  }: {
    children: ReactElement<{ width?: number; height?: number }>
  }) => cloneElement(children, { width: 640, height: 300 }),
}))

vi.mock('maplibre-gl', () => {
  class FakeMap {
    on() {}
    remove() {}
    loaded() {
      return false
    }
  }
  return { Map: FakeMap, Marker: class {}, setWorkerUrl: () => {} }
})

import { ElectionsView } from '@/components/elections/elections-view'
import { RegisteredChart } from '@/components/elections/registered-chart'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { isCounted } from '@/lib/elections/turnout'
import { ready } from './ready'

const data = ELECTIONS_DATA
const counted = data.elections.filter(isCounted)

const text = (container: HTMLElement) => container.textContent ?? ''

describe('the turnout chart', () => {
  it('draws one point per election, hollow for the three preliminary ones, with a label for each kind', () => {
    const { container } = render(<TurnoutChart elections={counted} />)

    expect(container.querySelectorAll('circle[data-election]')).toHaveLength(24)
    expect(
      [...container.querySelectorAll('circle[data-election]')].filter(
        (c) => c.getAttribute('fill') === 'var(--card)',
      ),
    ).toHaveLength(3)
    for (const label of [
      'State general',
      'Presidential primary',
      'State primary',
      'City (March)',
    ]) {
      expect(text(container)).toContain(label)
    }
    expect(screen.getByRole('heading', { name: 'Citywide Turnout' })).toBeInTheDocument()
  })
})

describe('the registered voters chart', () => {
  it('stacks the three wards for every election, and labels the wards and every other year', () => {
    const { container } = render(<RegisteredChart elections={counted} />)

    for (const label of ['Ward 1', 'Ward 2', 'Ward 3', '2015', '2017', '2025'])
      expect(text(container)).toContain(label)
    expect(text(container)).not.toContain('2016')
    expect(container.querySelectorAll('.recharts-bar')).toHaveLength(3)
  })
})

describe('registered voters and residents', () => {
  it('shows registered voters beside residents, with the end year in each label and a gap for 2026', () => {
    const { container } = render(
      <RegisteredVsResidents population={data.population} elections={counted} />,
    )

    expect(text(container)).toContain('Residents 15,481 (2025)')
    expect(text(container)).toContain('Registered voters 10,142 (2026)')
    const dots = ['residents', 'registered'].map(
      (series) => container.querySelectorAll(`circle[data-series="${series}"]`).length,
    )
    expect(dots).toEqual([16, 12])
    expect(container.querySelectorAll('circle[data-hollow]')).toHaveLength(1)
    expect(text(container)).toContain("Registered voters are the March city election's count.")
  })
})

describe('the charts beside the picker', () => {
  it('show every election whichever one is picked', () => {
    const { container } = render(<ElectionsView file={ready(data)} />)
    const points = container.querySelectorAll('circle[data-election]').length
    const picker = within(screen.getByRole('complementary', { name: 'Election' }))

    fireEvent.click(picker.getByRole('tab', { name: '2018' }))

    expect(picker.getByRole('tab', { selected: true })).toHaveTextContent('2018')
    expect(container.querySelectorAll('circle[data-election]')).toHaveLength(points)
  })
})

describe('the elections page', () => {
  it('keeps registered voters beside residents, and leaves growth to the population page', () => {
    render(<ElectionsView file={ready(data)} />)

    expect(
      screen.getByRole('heading', { name: 'Registered Voters vs. Residents' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('slider', { hidden: true })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /^Growth since/ })).not.toBeInTheDocument()
  })
})
