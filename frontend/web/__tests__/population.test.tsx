import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { cloneElement, type ReactElement } from 'react'
import { render, screen, within } from '@testing-library/react'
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

import { GrowthChart } from '@/components/population/growth-chart'
import { CountChart } from '@/components/population/count-chart'
import { PopulationTiles } from '@/components/population/population-tiles'
import { PopulationView } from '@/components/population/population-view'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import {
  changeFor,
  growthSince,
  niceStep,
  popFor,
  signed,
  yearTicks,
} from '@/lib/population/population'

const data = ELECTIONS_DATA
describe('the population series', () => {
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

describe('the population charts', () => {
  it('compares growth since the chosen year, with a line for each place', () => {
    const { container } = render(<GrowthChart population={data.population} since={2020} />)

    expect(screen.getByRole('heading', { name: 'Growth' })).toBeInTheDocument()
    expect(container.querySelectorAll('.recharts-line')).toHaveLength(5)
  })

  it('share one legend of the five places, between the charts and the slider', () => {
    render(<PopulationView population={data.population} />)
    const legend = screen.getByRole('list', { name: 'Places' })
    expect(
      within(legend)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Lebanon', 'Grafton County', 'New Hampshire', 'Hanover', 'Claremont'])
    const card = legend.parentElement!
    expect(within(card).getByRole('heading', { name: 'Resident Count' })).toBeInTheDocument()
    expect(within(card).getByRole('heading', { name: 'Growth' })).toBeInTheDocument()
    const [slider] = within(card).getAllByRole('slider', { hidden: true })
    const growth = within(card).getByRole('heading', { name: 'Growth' })
    expect(growth.compareDocumentPosition(legend) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(legend.compareDocumentPosition(slider) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})

describe('the population page', () => {
  it('opens with its own heading, and says where the estimates come from', () => {
    render(<PopulationView population={data.population} />)

    expect(
      screen.getByRole('heading', { level: 1, name: "Lebanon's Population" }),
    ).toBeInTheDocument()
    // Once under the tiles, and once in the fold-out.
    const [underTiles, inFoldOut] = screen.getAllByRole('link', {
      name: 'U.S. Census Bureau, Population Estimates Program',
    })
    expect(underTiles.closest('details')).toBeNull()
    const foldOut = inFoldOut.closest('details')!
    expect(foldOut).not.toHaveAttribute('open')
    expect(foldOut.querySelector('summary')).toHaveTextContent('About these numbers')
  })

  it('starts at 2020', () => {
    render(<PopulationView population={data.population} />)

    expect(
      screen.getByRole('heading', { level: 2, name: 'Population Change by Year' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('2020')
    expect(screen.queryByRole('button', { name: 'Since 2010' })).not.toBeInTheDocument()
  })

  it('moves the start year with the keyboard on the slider', async () => {
    const user = userEvent.setup()
    render(<PopulationView population={data.population} />)
    // Base UI hides the thumb until it has measured the track, and jsdom has no layout.
    const slider = screen.getAllByRole('slider', { hidden: true })[0]
    expect(document.getElementById(slider.getAttribute('aria-labelledby')!)).toHaveTextContent(
      'Start year',
    )
    expect(slider).toHaveValue('2020')

    slider.focus()
    await user.keyboard('{ArrowLeft}{ArrowLeft}')

    expect(screen.getByRole('status')).toHaveTextContent('2018')
  })
})

describe('the residents chart', () => {
  // The y labels are the only ones with a thousands comma, since years have none.
  const ticks = (container: HTMLElement) =>
    [...container.querySelectorAll('text')]
      .map((t) => t.textContent ?? '')
      .filter((t) => /^\d+,\d{3}$/.test(t))
      .map((t) => Number(t.replace(',', '')))

  it('shows one count for each year from the chosen one, on a scale fitted to them', () => {
    const wide = render(<CountChart population={data.population} since={2010} />)
    // Three towns, each with a point for every year.
    expect(wide.container.querySelectorAll('.recharts-line-dot')).toHaveLength(3 * 16)
    const widest = ticks(wide.container)
    expect(widest.length).toBeGreaterThan(2)
    wide.unmount()

    const narrow = render(<CountChart population={data.population} since={2023} />)
    expect(narrow.container.querySelectorAll('.recharts-line-dot')).toHaveLength(3 * 3)
    expect(Math.min(...ticks(narrow.container))).toBeGreaterThan(Math.min(...widest))
  })

  it('labels the last year however many there are', () => {
    expect(yearTicks([2020, 2021, 2022])).toEqual([2020, 2021, 2022])
    expect(yearTicks(data.population.years).at(-1)).toBe(2025)
  })
})

describe('the change between two years', () => {
  const population = {
    years: [2020, 2021, 2022],
    places: [{ name: 'Lebanon', values: [200, 220, 209] }],
  }

  it('is a count and a percent', () => {
    expect(changeFor(data.population, 'Lebanon', 2024, 2025)).toEqual({
      count: 165,
      percent: (15481 / 15316 - 1) * 100,
    })
    expect(signed(changeFor(data.population, 'Lebanon', 2020, 2025)!.percent)).toBe('+8.2')
    expect(signed(changeFor(data.population, 'New Hampshire', 2020, 2025)!.percent)).toBe('+2.7')
  })

  it('is negative for a decline', () => {
    const change = changeFor(population, 'Lebanon', 2021, 2022)!
    expect(change.count).toBe(-11)
    expect(change.percent).toBeCloseTo(-5, 6)
  })

  it('is null for a year or a place that is not in the file', () => {
    expect(changeFor(population, 'Lebanon', 2019, 2022)).toBeNull()
    expect(changeFor(population, 'Lebanon', 2022, 2023)).toBeNull()
    expect(changeFor(population, 'New Hampshire', 2020, 2022)).toBeNull()
    expect(changeFor(population, 'Lebanon', 2022, 2022)).toBeNull()
  })
})

describe('the tiles', () => {
  const tile = (name: string) => screen.getByRole('group', { name })

  it('sit above the slider with the total and two changes, each beside the state', () => {
    render(<PopulationView population={data.population} />)

    expect(tile('Total Population, 2025')).toHaveTextContent('15,481New Hampshire: 1,415,342')
    expect(screen.getByText(/Estimates for 2026 are expected in mid-2027\./)).toBeInTheDocument()
    // Both change tiles read the same way: people, then the percent beside the state's.
    expect(tile('Population Change, 2020 to 2025')).toHaveTextContent(
      '+1,172+8.2%. New Hampshire: +2.7%',
    )
    expect(screen.queryByRole('group', { name: 'Population Change, 2024 to 2025' })).toBeNull()
    const slider = screen.getAllByRole('slider', { hidden: true })[0]
    expect(
      tile('Total Population, 2025').compareDocumentPosition(slider) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  // The colored characters of a tile, with their classes.
  const colored = (name: string) =>
    [...tile(name).querySelectorAll('.text-success, .text-destructive')].map((sign) => [
      sign.textContent,
      sign.className,
    ])

  it('color only the sign of a rise, on each figure', () => {
    render(<PopulationView population={data.population} />)

    const rise = ['+', 'text-success']
    expect(colored('Population Change, 2020 to 2025')).toEqual([rise, rise, rise])
    expect(tile('Population Change, 2020 to 2025').querySelector('svg')).toBeNull()
  })

  it('color the sign of a fall', () => {
    const falling = { years: [2020, 2021], places: [{ name: 'Lebanon', values: [15000, 13500] }] }
    render(<PopulationTiles population={falling} />)

    const fall = ['−', 'text-destructive']
    expect(tile('Population Change, 2020 to 2021')).toHaveTextContent('−1,500−10.0%')
    expect(colored('Population Change, 2020 to 2021')).toEqual([fall, fall])
    expect(tile('Population Change, 2020 to 2021')).not.toHaveTextContent('New Hampshire')
  })

  it('show no change as 0, with no sign and no color', () => {
    const flat = { years: [2020, 2021], places: [{ name: 'Lebanon', values: [15000, 15000] }] }
    render(<PopulationTiles population={flat} />)

    expect(tile('Population Change, 2020 to 2021')).toHaveTextContent(
      'Population Change, 2020 to 202100%',
    )
    expect(colored('Population Change, 2020 to 2021')).toEqual([])
  })

  it('leave out a figure whose years are not in the file', () => {
    const gap = { years: [2018, 2025], places: [{ name: 'Lebanon', values: [14000, 15000] }] }
    render(<PopulationTiles population={gap} />)

    expect(tile('Total Population, 2025')).toHaveTextContent('15,000')
    expect(screen.queryByRole('group', { name: /^Population Change, / })).not.toBeInTheDocument()
  })

  it('keep the latest figures when the slider moves', async () => {
    const user = userEvent.setup()
    render(<PopulationView population={data.population} />)

    screen.getAllByRole('slider', { hidden: true })[0].focus()
    await user.keyboard('{ArrowLeft}{ArrowLeft}')

    expect(screen.getByRole('status')).toHaveTextContent('2018')
    expect(tile('Total Population, 2025')).toHaveTextContent('15,481')
    expect(tile('Population Change, 2020 to 2025')).toHaveTextContent('+8.2%')
  })
})

describe('sharp one-year changes', () => {
  const note = () => screen.queryByTestId('jumps-note')?.textContent ?? ''

  it('are named under the growth chart, without a cause, while they are in view', () => {
    const early = render(<GrowthChart population={data.population} since={2020} />)
    expect(note()).toContain(
      'Hanover falls 13% in 2021, Hanover rises 19% in 2022. The cause is not confirmed.',
    )
    early.unmount()

    render(<GrowthChart population={data.population} since={2022} />)
    expect(note()).not.toContain('Sharp one-year changes')
  })

  it('keep the room of the longest note, so the card does not jump', () => {
    const { container } = render(<GrowthChart population={data.population} since={2022} />)
    const held = container.querySelector('p[aria-hidden]')!
    expect(held).toHaveClass('invisible')
    expect(held.textContent).toContain('Hanover falls 13% in 2021')
  })
})
