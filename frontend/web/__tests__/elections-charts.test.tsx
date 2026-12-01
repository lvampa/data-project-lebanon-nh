import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { cloneElement, type ReactElement } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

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
import { GrowthChart } from '@/components/elections/growth-chart'
import { PopulationSection } from '@/components/elections/population-section'
import { RegisteredChart } from '@/components/elections/registered-chart'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { getElectionsData } from '@/lib/elections'
import { electionId, isCounted } from '@/lib/elections/turnout'

const data = getElectionsData()
const counted = data.elections.filter(isCounted)
const latest = electionId(counted.at(-1)!)

const text = (container: HTMLElement) => container.textContent ?? ''

describe('the turnout chart', () => {
  it('draws one point per election, hollow for the three preliminary ones, with a label for each kind', () => {
    const { container } = render(
      <TurnoutChart elections={counted} selectedId={latest} onSelect={() => {}} />,
    )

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
    expect(screen.getByRole('heading', { name: 'Turnout over the years' })).toBeInTheDocument()
  })

  it('selects the election whose point is clicked, and rings the selected one', () => {
    const onSelect = vi.fn()
    const { container } = render(
      <TurnoutChart elections={counted} selectedId={latest} onSelect={onSelect} />,
    )

    fireEvent.click(container.querySelector('circle[data-election="2020-11-03-general"]')!)

    expect(onSelect).toHaveBeenCalledWith('2020-11-03-general')
    expect(container.querySelector(`circle[data-election="${latest}"]`)).toHaveAttribute(
      'stroke-width',
      '2.5',
    )
  })
})

describe('the registered voters chart', () => {
  it('stacks the three wards for every election, and labels the wards and every other year', () => {
    const { container } = render(
      <RegisteredChart elections={counted} selectedId={latest} onSelect={() => {}} />,
    )

    for (const label of ['Ward 1', 'Ward 2', 'Ward 3', '2015', '2017', '2025'])
      expect(text(container)).toContain(label)
    expect(text(container)).not.toContain('2016')
    expect(container.querySelectorAll('.recharts-bar')).toHaveLength(3)
  })

  it('selects an election from its column', () => {
    const onSelect = vi.fn()
    const { container } = render(
      <RegisteredChart elections={counted} selectedId={latest} onSelect={onSelect} />,
    )

    fireEvent.click(
      container.querySelector('.recharts-bar-rectangle path, .recharts-bar-rectangle')!,
    )

    expect(onSelect).toHaveBeenCalledTimes(1)
    expect(onSelect.mock.calls[0][0]).toBe('2015-03-10-city')
  })
})

describe('the population charts', () => {
  it('compares growth since the chosen year, with a labelled line for each place', () => {
    const { container } = render(<GrowthChart population={data.population} since={2020} />)

    expect(screen.getByRole('heading', { name: 'Growth since 2020, compared' })).toBeInTheDocument()
    for (const label of [
      'Lebanon +8.2%',
      'New Hampshire +',
      'Grafton County +',
      'Hanover',
      'Claremont',
    ]) {
      expect(text(container)).toContain(label)
    }
  })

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

describe('the population section', () => {
  it('starts at 2020, and a preset moves the headline, the sentence and the chart title', async () => {
    const user = userEvent.setup()
    render(<PopulationSection data={data} />)
    expect(screen.getByText('15,481')).toBeInTheDocument()
    expect(screen.getByText(/up 8\.2%/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Since 2010' }))

    expect(screen.getByText(/up 17\.7%/)).toBeInTheDocument()
    expect(screen.getByText(/a gain of 2,327 residents/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Growth since 2010, compared' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Since 2010' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('moves the start year with the keyboard on the slider', async () => {
    const user = userEvent.setup()
    render(<PopulationSection data={data} />)
    // Base UI hides the thumb until it has measured the track, and jsdom has no layout.
    const slider = screen.getByRole('slider', { hidden: true })
    expect(document.getElementById(slider.getAttribute('aria-labelledby')!)).toHaveTextContent(
      'Growth since',
    )
    expect(slider).toHaveValue('2020')

    slider.focus()
    await user.keyboard('{ArrowLeft}{ArrowLeft}')

    expect(screen.getByRole('heading', { name: 'Growth since 2018, compared' })).toBeInTheDocument()
  })
})

describe('the selection', () => {
  it('moves the map picker and the headline when a chart point is clicked', () => {
    const { container } = render(<ElectionsView data={data} />)
    expect(
      screen.getByText(/turnout in the November 3, 2026 state general election/),
    ).toBeInTheDocument()

    fireEvent.click(container.querySelector('circle[data-election="2018-03-13-city"]')!)

    expect(screen.getByText(/turnout in the March 13, 2018 city election/)).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: '2018', selected: true })).toBeInTheDocument()
  })
})
