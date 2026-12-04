import '@testing-library/jest-dom/vitest'
import { describe, it, expect } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { SiteFooter } from '@project/ui/components/site/site-footer'

function column(title: string) {
  const heading = screen.getByRole('heading', { name: title })
  return within(heading.parentElement!).getAllByRole('link')
}

describe('SiteFooter', () => {
  it('repeats the topics under Explore, linking only the ones that are ready', () => {
    render(<SiteFooter />)
    const heading = screen.getByRole('heading', { name: 'Explore' })
    expect(heading.parentElement!.textContent).toBe(
      'ExploreElectionsPublic safetyPopulationPropertiesComing soon',
    )
    expect(column('Explore').map((link) => link.textContent)).toEqual([
      'Elections',
      'Public safety',
      'Population',
    ])
  })

  it('links About the data and the three policies under About', () => {
    render(<SiteFooter />)
    expect(column('About').map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['About the data', '/about'],
      ['AI policy', '/ai-policy'],
      ['Privacy', '/privacy'],
      ['Terms', '/terms'],
    ])
  })

  it('links Support, Contact and data removal under the name', () => {
    render(<SiteFooter />)
    const reach = screen.getByRole('navigation', { name: 'Reach the project' })
    expect(
      within(reach)
        .getAllByRole('link')
        .map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([
      ['Support the project', '/support'],
      ['Contact', '/contact'],
      ['Request data removal', '/data-removal'],
    ])
  })

  it('links the three policies as pages that are ready, not as coming soon', () => {
    render(<SiteFooter />)
    const heading = screen.getByRole('heading', { name: 'About' })
    expect(heading.parentElement!.textContent).not.toContain('Coming soon')
  })

  it('opens with a call-out that links to About the data', () => {
    render(<SiteFooter />)
    const callout = screen.getByRole('region', { name: /independent, nonpartisan project/ })
    expect(within(callout).getByRole('link', { name: 'Learn more about us' })).toHaveAttribute(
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
