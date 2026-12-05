import Link from 'next/link'
import type { MDXComponents } from 'mdx/types'
import type { ReactNode } from 'react'

// Headings use the type scale, and the rest uses the body size. Colors are tokens, so a page
// written in plain Markdown follows the brand without any classes of its own.
const components: MDXComponents = {
  h1: ({ children }) => <h1 className="mb-6 text-pretty text-display-2">{children}</h1>,
  // An id from the heading's text, so another page can link to a section: "Police log" is
  // /about#police-log.
  h2: ({ children }) => (
    <h2 id={headingId(children)} className="mt-12 mb-3 scroll-mt-24 text-pretty text-display-3">
      {children}
    </h2>
  ),
  h3: ({ children }) => <h3 className="mt-8 mb-2 text-pretty text-lg font-semibold">{children}</h3>,
  p: ({ children }) => <p className="mt-4 text-base leading-7">{children}</p>,
  ul: ({ children }) => <ul className="mt-4 list-disc space-y-2 pl-6 leading-7">{children}</ul>,
  ol: ({ children }) => <ol className="mt-4 list-decimal space-y-2 pl-6 leading-7">{children}</ol>,
  li: ({ children }) => <li className="pl-1">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  hr: () => <hr className="my-10 border-border" />,
  a: ({ href = '', children }) => {
    const className = 'font-medium text-primary underline underline-offset-4 hover:no-underline'
    // A path on this site goes through the router. A mailto or another site stays a plain link.
    return href.startsWith('/') ? (
      <Link href={href} className={className}>
        {children}
      </Link>
    ) : (
      <a href={href} className={className}>
        {children}
      </a>
    )
  },
}

export function headingId(children: ReactNode) {
  if (typeof children !== 'string') return undefined
  return children
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

export function useMDXComponents(): MDXComponents {
  return components
}
