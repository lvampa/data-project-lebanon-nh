import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { cloneElement, type ReactElement } from 'react'
import { render, screen } from '@testing-library/react'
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
import { PopulationView } from '@/components/population/population-view'
import { getElectionsData } from '@/lib/elections'
import { growthSince, niceStep, popFor, signed, yearTicks } from '@/lib/population/population'

const data = getElectionsData()
const text = (container: HTMLElement) => container.textContent ?? ''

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
})

describe('the population page', () => {
  it('opens with its own heading, and says where the estimates come from', () => {
    render(<PopulationView population={data.population} />)

    expect(
      screen.getByRole('heading', { level: 1, name: "Lebanon's population" }),
    ).toBeInTheDocument()
    const source = screen.getByRole('link', {
      name: 'U.S. Census Bureau, Population Estimates Program',
    })
    const foldOut = source.closest('details')!
    expect(foldOut).not.toHaveAttribute('open')
    expect(foldOut.querySelector('summary')).toHaveTextContent('About these numbers')
  })

  it('starts at 2020, and says how to use the slider', () => {
    render(<PopulationView population={data.population} />)

    expect(screen.getByRole('heading', { name: 'Residents, 2020 to 2025' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Growth since 2020, compared' })).toBeInTheDocument()
    expect(screen.getByText('Drag to pick a starting year.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Since 2010' })).not.toBeInTheDocument()
  })

  it('moves the start year with the keyboard on the slider', async () => {
    const user = userEvent.setup()
    render(<PopulationView population={data.population} />)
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

describe('the residents chart', () => {
  const lebanon = popFor(data.population, 'Lebanon')
  // The y labels are the only ones with a thousands comma, since years have none.
  const ticks = (container: HTMLElement) =>
    [...container.querySelectorAll('text')]
      .map((t) => t.textContent ?? '')
      .filter((t) => /^\d+,\d{3}$/.test(t))
      .map((t) => Number(t.replace(',', '')))

  it('shows one count for each year from the chosen one, on a scale fitted to them', () => {
    const wide = render(<CountChart values={lebanon} years={data.population.years} since={2010} />)
    expect(wide.container.querySelectorAll('.recharts-line-dot')).toHaveLength(16)
    const widest = ticks(wide.container)
    expect(widest.length).toBeGreaterThan(2)
    wide.unmount()

    const narrow = render(
      <CountChart values={lebanon} years={data.population.years} since={2023} />,
    )
    expect(narrow.container.querySelectorAll('.recharts-line-dot')).toHaveLength(3)
    expect(Math.min(...ticks(narrow.container))).toBeGreaterThan(Math.min(...widest))
  })

  it('labels the last year however many there are', () => {
    expect(yearTicks([2020, 2021, 2022])).toEqual([2020, 2021, 2022])
    expect(yearTicks(data.population.years).at(-1)).toBe(2025)
  })
})

describe('the total population card', () => {
  it('sits above the slider, shaded, with the latest estimate and no chart', () => {
    render(<PopulationView population={data.population} />)

    const card = screen.getByRole('group', { name: 'Total population' })
    expect(card).toHaveTextContent(/^15,481U\.S\. Census Bureau estimate, 2025$/)
    expect(card).toHaveClass('bg-accent')
    expect(card.querySelector('svg')).toBeNull()
    const slider = screen.getByRole('slider', { hidden: true })
    expect(card.compareDocumentPosition(slider) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('keeps the latest estimate when the slider moves', async () => {
    const user = userEvent.setup()
    render(<PopulationView population={data.population} />)
    const card = screen.getByRole('group', { name: 'Total population' })

    screen.getByRole('slider', { hidden: true }).focus()
    await user.keyboard('{ArrowLeft}{ArrowLeft}')

    expect(screen.getByRole('heading', { name: 'Residents, 2018 to 2025' })).toBeInTheDocument()
    expect(card).toHaveTextContent('15,481')
  })
})
