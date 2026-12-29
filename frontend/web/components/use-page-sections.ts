'use client'
import { useEffect, useState, type RefObject } from 'react'

export interface Section {
  id: string
  label: string
}

// A section is any h2 with an id inside the root. Its link reads the heading's
// data-section-label when it has one, for a heading that carries more than its name.
const HEADINGS = 'h2[id]'

function readSections(root: HTMLElement): Section[] {
  return [...root.querySelectorAll<HTMLElement>(HEADINGS)].map((heading) => ({
    id: heading.id,
    label: heading.dataset.sectionLabel ?? heading.textContent?.trim() ?? '',
  }))
}

const same = (a: Section[], b: Section[]) =>
  a.length === b.length && a.every((s, i) => s.id === b[i].id && s.label === b[i].label)

// The sections on the page, in order, kept up to date as sections appear and go, such as a
// section that shows only for some elections. The list keeps its identity while it is unchanged.
export function usePageSections(root: RefObject<HTMLElement | null>): Section[] {
  const [sections, setSections] = useState<Section[]>([])

  useEffect(() => {
    const element = root.current
    if (!element) return
    const update = () => {
      const next = readSections(element)
      setSections((current) => (same(current, next) ? current : next))
    }
    update()
    const observer = new MutationObserver(update)
    observer.observe(element, { childList: true, subtree: true, characterData: true })
    return () => observer.disconnect()
  }, [root])

  return sections
}
