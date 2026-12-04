import type { ReactNode } from 'react'

// The fold-out under a page's figures that says where they come from and how they are counted.
export function AboutTheseNumbers({ children }: { children: ReactNode }) {
  return (
    <details className="mt-5 border-t border-border pt-3 text-sm">
      <summary className="cursor-pointer font-medium text-primary">About these numbers</summary>
      {children}
    </details>
  )
}
