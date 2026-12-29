import type { Metadata } from 'next'
import type { ReactNode } from 'react'

// The page itself is a client component, which cannot export metadata.
export const metadata: Metadata = {
  title: 'Public Safety - Lebanon Data Project',
  description: "Lebanon's police log: where and when calls happen, and what they were.",
}

export default function PublicSafetyLayout({ children }: { children: ReactNode }) {
  return children
}
