import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: () => {},
  Map: class {
    on() {}
    remove() {}
  },
  Marker: class {},
}))

import { ElectionsView } from '@/components/elections/elections-view'
import { raceAnchors } from '@/lib/elections/questions'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { ready } from './ready'

const data = ELECTIONS_DATA
const region = (name: string) => screen.getByRole('region', { name })
const column = () => within(screen.getByRole('complementary', { name: 'Election' }))
const trigger = () => screen.getByRole('button', { name: /^Election:/ })

afterEach(() => {
  window.location.hash = ''
})

describe('the one election picker', () => {
  it('drives the ward turnout and every results section', async () => {
    const user = userEvent.setup()
    render(<ElectionsView file={ready(data)} />)
    const sections = [
      'Voter Turnout by Ward',
      'Elected Official Race Results',
      'School Board Results',
      'Ballot Question Results',
    ]
    const before = sections.map((name) => region(name).textContent)

    await user.click(column().getByRole('tab', { name: '2025' }))

    const after = sections.map((name) => region(name).textContent)
    after.forEach((text, i) => expect(text).not.toEqual(before[i]))
    expect(region('Voter Turnout by Ward')).toBeInTheDocument()
    expect(
      screen.getAllByRole('tablist').filter((l) => l.textContent?.includes('2015')),
    ).toHaveLength(1)
  })

  it('leaves the turnout charts and the question history as they are', async () => {
    const user = userEvent.setup()
    render(<ElectionsView file={ready(data)} />)
    const still = () => [
      region('Voter Turnout Over Time').textContent,
      screen.getByRole('heading', { name: 'Full Election Data' }).closest('section')!.textContent,
    ]
    const before = still()

    await user.click(column().getByRole('tab', { name: '2025' }))

    expect(still()).toEqual(before)
  })

  it('shows the empty results message in each results section for an election with neither', async () => {
    const user = userEvent.setup()
    render(<ElectionsView file={ready(data)} />)

    await user.click(column().getByRole('tab', { name: '2020' }))
    await user.click(column().getByRole('button', { name: /State general · Nov 3/ }))

    expect(screen.getAllByText('No results here for this election.')).toHaveLength(3)
  })

  it('shows the picked election on the phone trigger, which opens the picker in a sheet', async () => {
    const user = userEvent.setup()
    render(<ElectionsView file={ready(data)} />)
    expect(trigger()).toHaveTextContent('City · Mar 10, 2026')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await user.click(trigger())
    const sheet = () => screen.getByRole('dialog', { name: 'Pick an Election' })
    // A year keeps the sheet open, and choosing an election closes it.
    await user.click(within(sheet()).getByRole('tab', { name: '2025' }))
    await user.click(within(sheet()).getByRole('button', { name: /City \(March\) · Mar 11/ }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger()).toHaveTextContent('City · Mar 11, 2025')
  })

  it('opens a race link’s election for the whole page', () => {
    Element.prototype.scrollIntoView = vi.fn()
    const election = data.elections.find((e) => e.date === '2025-03-11')!
    const [anchor] = raceAnchors(
      election.date,
      election.races!.map((race) => race.office),
    )
    window.location.hash = `#${anchor}`

    render(<ElectionsView file={ready(data)} />)

    expect(trigger()).toHaveTextContent('City · Mar 11, 2025')
    expect(column().getByRole('button', { name: /City \(March\) · Mar 11/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(document.getElementById(anchor)).toBeInTheDocument()
  })
})
