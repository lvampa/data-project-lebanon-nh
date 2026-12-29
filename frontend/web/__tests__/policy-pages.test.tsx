import '@testing-library/jest-dom/vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import * as runtime from 'react/jsx-runtime'
import { evaluate } from '@mdx-js/mdx'
import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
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
})
