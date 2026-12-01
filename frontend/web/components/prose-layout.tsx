// The frame for long-form pages written in MDX: one readable column, about 65 characters wide.
// Each route's layout.tsx re-exports it, so a page needs only its page.mdx.
export function ProseLayout({ children }: { children: React.ReactNode }) {
  return <article className="mx-auto w-full max-w-prose py-10 md:py-16">{children}</article>
}
