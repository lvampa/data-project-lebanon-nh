import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi, beforeEach, onTestFinished } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { usePathname } from 'next/navigation'
import { NAV_ITEMS } from '@project/ui/components/site/nav-items'
import { SiteHeader } from '@project/ui/components/site/site-header'

vi.mock('next/navigation', () => ({
  usePathname: vi.fn(() => '/'),
}))

const mockedUsePathname = vi.mocked(usePathname)

// No topic is coming soon right now, so these tests add one to keep the chip covered.
const SOON = { label: 'Soon topic', href: '/soon', soon: true }

function withSoonTopic() {
  NAV_ITEMS.push(SOON)
  onTestFinished(() => {
    NAV_ITEMS.splice(NAV_ITEMS.indexOf(SOON), 1)
  })
}

function desktopNav() {
  return screen.getByRole('navigation', { name: 'Main' })
}

describe('SiteHeader', () => {
  beforeEach(() => {
    mockedUsePathname.mockReturnValue('/')
  })

  it('links the brand to the home page', () => {
    render(<SiteHeader />)
    for (const brand of screen.getAllByRole('link', { name: 'Lebanon Data Project home' })) {
      expect(brand).toHaveAttribute('href', '/')
    }
  })

  it('lists the five topics in order', () => {
    render(<SiteHeader />)
    const text = desktopNav().textContent ?? ''
    const order = ['Elections', 'Public Safety', 'Population', 'Properties', 'Government'].map(
      (label) => text.indexOf(label),
    )
    expect(order.every((at) => at >= 0)).toBe(true)
    expect(order).toEqual([...order].sort((a, b) => a - b))
  })

  it('links every topic', () => {
    render(<SiteHeader />)
    const links = within(desktopNav()).getAllByRole('link')
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['Elections', '/elections'],
      ['Public Safety', '/public-safety'],
      ['Population', '/population'],
      ['Properties', '/properties'],
      ['Government', '/government'],
    ])
  })

  // The chip shows from xl up and the screen-reader text below it, so each topic has both.
  it('says each topic that is not ready is coming soon', () => {
    withSoonTopic()
    render(<SiteHeader />)
    for (const label of [SOON.label]) {
      const topic = within(desktopNav()).getByText(
        (_, element) => element?.tagName === 'SPAN' && element.firstChild?.textContent === label,
      )
      expect(topic.textContent).toBe(`${label}Coming soonComing soon`)
      expect(within(topic).getByText('Coming soon', { selector: '.sr-only' })).toHaveClass(
        'xl:hidden',
      )
    }
  })

  it('marks coming-soon topics in the phone menu too', async () => {
    withSoonTopic()
    const user = userEvent.setup()
    render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    const menu = within(await screen.findByRole('dialog', { name: 'Menu' }))
    expect(menu.getAllByText('Coming soon')).toHaveLength(1)
    const links = menu.getAllByRole('link').map((link) => link.textContent)
    expect(links).not.toContain(SOON.label)
    expect(menu.getByRole('link', { name: 'Elections' })).toHaveAttribute('href', '/elections')
  })

  it('drops the site name from the phone bar below the xs width, keeping the mark', () => {
    render(<SiteHeader />)
    const phoneBrand = screen.getAllByRole('link', { name: 'Lebanon Data Project home' })[0]
    const name = within(phoneBrand).getByText('Lebanon Data Project')
    expect(name).toHaveClass('hidden', 'xs:inline')
    expect(phoneBrand.querySelector('svg')).not.toBeNull()
  })

  it('links Support to the support page', () => {
    render(<SiteHeader />)
    for (const support of screen.getAllByRole('link', { name: 'Support' })) {
      expect(support).toHaveAttribute('href', '/support')
    }
  })

  it('marks the active topic, including nested pages', () => {
    mockedUsePathname.mockReturnValue('/public-safety/map')
    render(<SiteHeader />)
    const nav = desktopNav()
    expect(within(nav).getByRole('link', { name: 'Public Safety' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('opens the phone menu, with aria-expanded following it', async () => {
    const user = userEvent.setup()
    render(<SiteHeader />)
    const opener = screen.getByRole('button', { name: 'Open menu' })
    expect(opener).toHaveAttribute('aria-expanded', 'false')

    await user.click(opener)

    const menu = await screen.findByRole('dialog', { name: 'Menu' })
    expect(opener).toHaveAttribute('aria-expanded', 'true')
    expect(opener).toHaveAttribute('aria-controls', 'site-menu')
    expect(menu).toHaveAttribute('id', 'site-menu')
    expect(within(menu).getByRole('link', { name: 'Support the project' })).toHaveAttribute(
      'href',
      '/support',
    )
  })

  it('closes the phone menu with Escape and gives focus back to the menu button', async () => {
    const user = userEvent.setup()
    render(<SiteHeader />)
    const opener = screen.getByRole('button', { name: 'Open menu' })
    await user.click(opener)
    await screen.findByRole('dialog', { name: 'Menu' })

    await user.keyboard('{Escape}')

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(opener).toHaveFocus()
    expect(opener).toHaveAttribute('aria-expanded', 'false')
  })

  it('centers the logo in the phone menu, linked home, with the close button on the left', async () => {
    const user = userEvent.setup()
    render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    const menu = within(await screen.findByRole('dialog', { name: 'Menu' }))

    const bar = menu.getByRole('button', { name: 'Close menu' }).parentElement!
    expect(bar).toHaveClass('grid', 'h-16', 'px-5')
    expect([...bar.children].map((child) => child.getAttribute('aria-label') ?? '')).toEqual([
      'Close menu',
      'Lebanon Data Project home',
      '',
    ])
    expect(menu.getByRole('link', { name: 'Lebanon Data Project home' })).toHaveAttribute(
      'href',
      '/',
    )
  })

  it('closes the phone menu with its close button', async () => {
    const user = userEvent.setup()
    render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))

    await user.click(await screen.findByRole('button', { name: 'Close menu' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('closes the phone menu when a link in it is chosen, even for the page already open', async () => {
    const user = userEvent.setup()
    mockedUsePathname.mockReturnValue('/public-safety')
    render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    const menu = await screen.findByRole('dialog', { name: 'Menu' })

    await user.click(within(menu).getByRole('link', { name: 'Public Safety' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('closes the phone menu after navigating', async () => {
    const user = userEvent.setup()
    const { rerender } = render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    await screen.findByRole('dialog', { name: 'Menu' })

    mockedUsePathname.mockReturnValue('/properties')
    rerender(<SiteHeader />)

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })
})

describe('the phone menu when the window widens', () => {
  it('closes at the desktop width, so no backdrop or focus trap stays behind', async () => {
    const listeners = new Set<(event: { matches: boolean }) => void>()
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: (_: string, listener: (event: { matches: boolean }) => void) =>
        listeners.add(listener),
      removeEventListener: (_: string, listener: (event: { matches: boolean }) => void) =>
        listeners.delete(listener),
    }))
    const user = userEvent.setup()
    render(<SiteHeader />)
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    await screen.findByRole('dialog', { name: 'Menu' })

    act(() => listeners.forEach((listener) => listener({ matches: true })))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    vi.unstubAllGlobals()
  })
})
