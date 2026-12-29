import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { SectionContents } from '@/components/elections/section-contents'

const SECTIONS = [
  { id: 'one', label: 'One' },
  { id: 'two', label: 'Two' },
]

// Places each heading this many px below the top of the window, then scrolls.
async function scrollWithHeadingsAt(tops: Record<string, number>) {
  for (const [id, top] of Object.entries(tops)) {
    document.getElementById(id)!.getBoundingClientRect = () => ({ top }) as DOMRect
  }
  await act(async () => {
    window.dispatchEvent(new Event('scroll'))
    await new Promise((done) => requestAnimationFrame(() => done(null)))
  })
}

describe('the column of sections', () => {
  it('links each section and marks the one being read as the page scrolls', async () => {
    render(
      <>
        <SectionContents sections={SECTIONS} />
        <h2 id="one">One</h2>
        <h2 id="two">Two</h2>
      </>,
    )
    const one = screen.getByRole('link', { name: 'One' })
    const two = screen.getByRole('link', { name: 'Two' })
    expect(two).toHaveAttribute('href', '#two')

    await scrollWithHeadingsAt({ one: 400, two: 1200 })
    expect(one).toHaveAttribute('aria-current', 'location')

    await scrollWithHeadingsAt({ one: -800, two: 40 })
    expect(two).toHaveAttribute('aria-current', 'location')
    expect(one).not.toHaveAttribute('aria-current')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    history.replaceState(null, '', '/')
  })

  it('glides to a section on click, and puts it in the address', async () => {
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    render(
      <>
        <SectionContents sections={SECTIONS} />
        <h2 id="one">One</h2>
        <h2 id="two">Two</h2>
      </>,
    )
    document.getElementById('two')!.getBoundingClientRect = () => ({ top: 500 }) as DOMRect

    const notPrevented = fireEvent.click(screen.getByRole('link', { name: 'Two' }))
    await act(() => new Promise((done) => setTimeout(done, 400)))

    expect(notPrevented).toBe(false)
    expect(window.location.hash).toBe('#two')
    expect(scrollTo).toHaveBeenLastCalledWith(0, 500)
    expect(document.getElementById('two')).toHaveFocus()
  })
})
