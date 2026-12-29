import '@testing-library/jest-dom/vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import * as runtime from 'react/jsx-runtime'
import { evaluate } from '@mdx-js/mdx'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { useMDXComponents } from '../mdx-components'

const APP = join(__dirname, '..', 'app')

// Compiles a page.mdx the way next.config does, with the site's own components.
async function load(route: string) {
  const source = readFileSync(join(APP, route, 'page.mdx'), 'utf8')
  return evaluate(source, { ...runtime, useMDXComponents })
}

const POLICIES = [
  ['ai-policy', 'AI Policy'],
  ['privacy', 'Privacy Policy'],
  ['terms', 'Terms of Use'],
] as const
const PAGES = [['about', 'About the Data'], ...POLICIES] as const

describe.each(PAGES)('the %s page', (route, title) => {
  it('renders its h1', async () => {
    const { default: Page } = await load(route)
    render(<Page />)

    expect(screen.getByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('has a title and a description for the tab and search results', async () => {
    const { metadata } = (await load(route)) as unknown as {
      metadata: { title: string; description: string }
    }

    expect(metadata.title).toBe(`${title} - Lebanon Data Project`)
    expect(metadata.description.length).toBeGreaterThan(20)
  })

  it('leaves out the draft notes', async () => {
    const { default: Page } = await load(route)
    const { container } = render(<Page />)

    expect(container).not.toHaveTextContent(
      /Open questions|Notes for the team lead|not page text|working draft|Sentry|\[date\]/,
    )
  })
})

describe('the terms page', () => {
  it('has no placeholder text, and its sections run in order', async () => {
    const { default: Page } = await load('terms')
    const { container } = render(<Page />)

    expect(container).not.toHaveTextContent(/Pending|\[license\]/)
    const numbers = [...container.querySelectorAll('h2')].map((h2) =>
      Number.parseInt(h2.textContent!),
    )
    expect(numbers).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
  })

  it('licenses the data under CC BY 4.0 and limits liability', async () => {
    const { default: Page } = await load('terms')
    render(<Page />)

    expect(
      screen.getByRole('link', { name: 'Creative Commons Attribution 4.0 license' }),
    ).toHaveAttribute('href', 'https://creativecommons.org/licenses/by/4.0/')
    expect(
      screen.getByRole('heading', { level: 2, name: '9. Limits on Liability' }),
    ).toBeInTheDocument()
  })
})

const UPDATED = {
  'ai-policy': 'December 29, 2026',
  privacy: 'December 1, 2026',
  terms: 'December 1, 2026',
}

describe.each(POLICIES)('the %s page', (route) => {
  it('carries the update date', async () => {
    const { default: Page } = await load(route)
    const { container } = render(<Page />)

    expect(container).toHaveTextContent(`Last updated: ${UPDATED[route]}`)
  })
})

describe('the about page', () => {
  it("says the counts come within 13 of the city's, and keeps its links", async () => {
    const { default: Page } = await load('about')
    const { container } = render(<Page />)

    expect(container).toHaveTextContent("this site's count comes within 13 of the city's")
    expect(container).not.toHaveTextContent('within a dozen')
    const hrefs = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href'))
    expect(hrefs).toEqual(
      expect.arrayContaining([
        'https://www.lebanonnh.gov/232/Daily-Police-Log',
        '/ai-policy',
        '/privacy',
      ]),
    )
  })
})

describe('the AI policy page', () => {
  it('says how ballot summaries are made, labeled and not reviewed', async () => {
    const { default: Page } = await load('ai-policy')
    const { container } = render(<Page />)

    expect(
      screen.getByRole('heading', { level: 3, name: '4.4 Summarizing Ballot Questions' }),
    ).toBeInTheDocument()
    expect(container).toHaveTextContent("from the question's own wording")
    expect(container).toHaveTextContent('labeled as AI-written and unverified')
    expect(container).toHaveTextContent('No person reviews a summary before it is published.')
    expect(container).toHaveTextContent('cleaned values and ballot question summaries')
  })
})
