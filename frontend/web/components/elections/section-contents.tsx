'use client'
import { useEffect, useState } from 'react'
import { scrollToSection } from '@/lib/scroll-to-section'
import type { Section } from '@/components/use-page-sections'

// How far below the top of the window a heading counts as the one being read.
const READING_LINE = 160

// The page's sections in a column beside them, which stays in view as the page scrolls, with
// the one being read marked on the line. Before the first heading reaches the line, the first
// section counts as the one being read.
export function SectionContents({ sections }: { sections: Section[] }) {
  const [current, setCurrent] = useState(sections[0]?.id)

  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      const passed = sections.filter((section) => {
        const heading = document.getElementById(section.id)
        return heading !== null && heading.getBoundingClientRect().top <= READING_LINE
      })
      setCurrent(passed.at(-1)?.id ?? sections[0]?.id)
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      cancelAnimationFrame(frame)
    }
  }, [sections])

  return (
    <nav aria-label="Sections" className="sticky top-24 border-l-2 border-border text-sm">
      <ul>
        {sections.map((section) => {
          const on = section.id === current
          return (
            <li key={section.id}>
              <a
                href={`#${section.id}`}
                onClick={(event) => {
                  if (scrollToSection(section.id)) event.preventDefault()
                }}
                aria-current={on ? 'location' : undefined}
                className={
                  '-ml-0.5 block border-l-2 px-3.5 py-1.5 transition-colors ' +
                  (on
                    ? 'border-primary font-semibold text-primary'
                    : 'border-transparent text-muted-foreground hover:text-foreground')
                }
              >
                {section.label}
              </a>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
