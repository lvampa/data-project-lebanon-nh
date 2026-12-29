import '@testing-library/jest-dom/vitest'
import { describe, it, expect, onTestFinished } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { EXPLORE_ITEMS } from '@project/ui/components/site/nav-items'
import { SiteFooter } from '@project/ui/components/site/site-footer'

function column(title: string) {
  const heading = screen.getByRole('heading', { name: title })
  return within(heading.parentElement!).getAllByRole('link')
}

describe('SiteFooter', () => {
  it('lists the topics in Explore, and the city pages under Government', () => {
    render(<SiteFooter />)
    const linksOf = (title: string) =>
      column(title).map((link) => [link.textContent, link.getAttribute('href')])
    expect(linksOf('Explore')).toEqual([
      ['Elections', '/elections'],
      ['Public Safety', '/public-safety'],
      ['Police Incidents', '/incidents'],
      ['Population', '/population'],
      ['Properties', '/properties'],
    ])
    expect(linksOf('Government')).toEqual([
      ['Elected Officials', '/government/officials'],
      ['City Budget', '/government/budget'],
      ['Board Meetings', '/government/meetings'],
      ['City Staff', '/government/staff'],
    ])
  })

  // No topic is coming soon right now, so this adds one to keep the chip covered.
  it('lists a topic that is not ready as coming soon, without a link', () => {
    const soon = { label: 'Soon topic', href: '/soon', soon: true }
    EXPLORE_ITEMS.push(soon)
    onTestFinished(() => {
      EXPLORE_ITEMS.splice(EXPLORE_ITEMS.indexOf(soon), 1)
    })
    render(<SiteFooter />)
    const heading = screen.getByRole('heading', { name: 'Explore' })
    expect(heading.parentElement!.textContent).toContain('Soon topicComing soon')
    expect(column('Explore').map((link) => link.textContent)).not.toContain('Soon topic')
  })

  it('links About the data and the three policies under About', () => {
    render(<SiteFooter />)
    expect(column('About').map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['About the Data', '/about'],
      ['AI Policy', '/ai-policy'],
      ['Privacy', '/privacy'],
      ['Terms', '/terms'],
    ])
  })

  it('links Support, Contact and data removal under Get involved', () => {
    render(<SiteFooter />)
    expect(
      column('Get Involved').map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([
      ['Support the Project', '/support'],
      ['Contact', '/contact'],
      ['Request Data Removal', '/data-removal'],
    ])
  })

  it('links the three policies as pages that are ready, not as coming soon', () => {
    render(<SiteFooter />)
    const heading = screen.getByRole('heading', { name: 'About' })
    expect(heading.parentElement!.textContent).not.toContain('Coming soon')
  })

  it('opens with a call-out that links to About the data', () => {
    render(<SiteFooter />)
    const callout = screen.getByRole('region', {
      name: /makes the public records of Lebanon, New Hampshire/,
    })
    expect(within(callout).getByRole('link', { name: 'About the data' })).toHaveAttribute(
      'href',
      '/about',
    )
  })

  it('shows the current year', () => {
    render(<SiteFooter />)
    expect(
      screen.getByText(`© ${new Date().getFullYear()} Lebanon Data Project`),
    ).toBeInTheDocument()
  })
})
