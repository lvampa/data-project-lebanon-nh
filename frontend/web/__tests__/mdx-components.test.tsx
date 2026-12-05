import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { useMDXComponents as mdxComponents } from '../mdx-components'

// A marker on next/link's output, so a plain anchor can be told from a routed one.
vi.mock('next/link', () => ({
  default: ({ href, children, ...props }: React.ComponentProps<'a'>) => (
    <a data-next-link href={href} {...props}>
      {children}
    </a>
  ),
}))

const {
  a: Anchor,
  h1: H1,
  h2: H2,
} = mdxComponents() as Record<
  'a' | 'h1' | 'h2',
  (props: { href?: string; children: React.ReactNode }) => React.ReactElement
>

describe('mdx links', () => {
  it('sends a path on this site through next/link', () => {
    render(<Anchor href="/privacy">privacy policy</Anchor>)

    const link = screen.getByRole('link', { name: 'privacy policy' })
    expect(link).toHaveAttribute('href', '/privacy')
    expect(link).toHaveAttribute('data-next-link')
  })

  it.each(['mailto:person@example.com', 'https://example.com/page'])(
    'keeps %s as a plain anchor',
    (href) => {
      render(<Anchor href={href}>outside</Anchor>)

      const link = screen.getByRole('link', { name: 'outside' })
      expect(link).toHaveAttribute('href', href)
      expect(link).not.toHaveAttribute('data-next-link')
    },
  )
})

describe('mdx headings', () => {
  it('use the type scale, not pixel sizes', () => {
    render(
      <>
        <H1>One</H1>
        <H2>Two</H2>
      </>,
    )

    expect(screen.getByRole('heading', { level: 1 })).toHaveClass('text-display-2')
    expect(screen.getByRole('heading', { level: 2 })).toHaveClass('text-display-3')
  })
})

describe('mdx section headings', () => {
  it('get an id from their text, so another page can link to the section', () => {
    render(<H2>Police log</H2>)

    expect(screen.getByRole('heading', { level: 2, name: 'Police log' })).toHaveAttribute(
      'id',
      'police-log',
    )
  })
})
