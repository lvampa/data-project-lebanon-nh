import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ElectionsView } from '@/components/elections/elections-view'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import type { ElectionsFile } from '@/lib/elections/types'
import { ready } from './ready'

// The map needs WebGL, which jsdom lacks, and has nothing to do with the links.
vi.mock('@/components/elections/ward-map', () => ({ WardMap: () => null }))

const nav = () => within(screen.getByRole('navigation', { name: 'On this page' }))
const sectionLinks = () =>
  nav()
    .getAllByRole('link')
    .map((link) => link.getAttribute('href'))
const headingIds = () =>
  [...document.querySelectorAll('section > h2[id], section > div > h2[id]')].map((h) => `#${h.id}`)

// The latest election with results is a state one, which has no races, as in the live file.
const endsOnState: ElectionsFile = {
  ...ELECTIONS_DATA,
  elections: ELECTIONS_DATA.elections.map((e, i, all) =>
    i === all.length - 1 && e.kind !== 'city'
      ? { ...e, races: [], questions: all.find((x) => x.questions?.length)!.questions }
      : e,
  ),
}

describe('the section links', () => {
  it('keep every results section for an election with no races', async () => {
    render(<ElectionsView file={ready(endsOnState)} />)
    expect(await nav().findByRole('link', { name: 'Voter Turnout by Ward' })).toBeInTheDocument()
    expect(sectionLinks()).toContain('#school-heading')
    expect(sectionLinks()).toEqual(headingIds())
  })

  it('link every section heading on the page, and only those', async () => {
    render(<ElectionsView file={ready(ELECTIONS_DATA)} />)
    expect(await nav().findByRole('link', { name: 'Voter Turnout by Ward' })).toBeInTheDocument()
    expect(sectionLinks()).toEqual(headingIds())
  })

  it('stay the same when the picked election has no races', async () => {
    const user = userEvent.setup()
    render(<ElectionsView file={ready(ELECTIONS_DATA)} />)
    const picker = within(screen.getByRole('complementary', { name: 'Election' }))
    expect(await nav().findByRole('link', { name: 'School Board Results' })).toBeInTheDocument()
    const before = sectionLinks()

    await user.click(picker.getByRole('button', { name: /State general/ }))

    expect(sectionLinks()).toEqual(before)
    expect(sectionLinks()).toEqual(headingIds())
  })
})
