'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useState } from 'react'
import { Menu, X } from 'lucide-react'
import { useCloseAtDesktop } from '../../lib/use-close-at-desktop'
import { Sheet, SheetClose, SheetContent, SheetTitle, SheetTrigger } from '../ui/sheet'
import { ComingSoon, ComingSoonInNav } from './coming-soon'
import { LogoMark } from './logo-mark'
import { NAV_ITEMS, SUPPORT_HREF, isActive } from './nav-items'
import { useHideOnScroll } from './use-hide-on-scroll'

const supportClass =
  'inline-flex items-center justify-center rounded-full bg-highlight text-highlight-foreground font-semibold ' +
  'transition-colors hover:bg-highlight/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring'

// The phone header and the menu's top bar share it, so the logo does not move when the menu opens.
const phoneBar = 'grid h-16 grid-cols-[1fr_auto_1fr] items-center px-5'

function Brand() {
  return (
    <Link
      href="/"
      aria-label="Lebanon Data Project home"
      className="flex items-center gap-3 text-foreground"
    >
      <LogoMark size={44} strokeWidth={5.2} />
      <span className="hidden flex-col whitespace-nowrap lg:flex">
        <span className="text-lg leading-[22px] font-semibold">Lebanon Data Project</span>
        <span className="hidden font-mono text-[11px] leading-[14px] font-medium uppercase tracking-[0.08em] text-muted-foreground xl:block">
          Lebanon, NH · public records
        </span>
      </span>
    </Link>
  )
}

// The mark and the name, so a phone visitor knows the site at a glance.
function PhoneBrand({ onClick }: { onClick?: () => void }) {
  return (
    <Link
      href="/"
      aria-label="Lebanon Data Project home"
      onClick={onClick}
      className="flex items-center gap-2 text-foreground"
    >
      <LogoMark size={28} strokeWidth={6} />
      <span className="hidden text-sm font-semibold whitespace-nowrap xs:inline">
        Lebanon Data Project
      </span>
    </Link>
  )
}

export function SiteHeader() {
  const pathname = usePathname() ?? '/'
  const hidden = useHideOnScroll()
  // The menu belongs to the page it was opened on, so navigating closes it.
  const [menuPath, setMenuPath] = useState<string | null>(null)
  const menuOpen = menuPath === pathname
  const setMenuOpen = (open: boolean) => setMenuPath(open ? pathname : null)
  useCloseAtDesktop(menuOpen, () => setMenuPath(null))

  return (
    <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
      <header
        className={
          'sticky top-0 z-40 bg-background motion-safe:transition-transform motion-safe:duration-300 ' +
          (hidden && !menuOpen ? '-translate-y-full' : 'translate-y-0')
        }
      >
        <div className={phoneBar + ' mx-auto max-w-7xl md:hidden'}>
          <SheetTrigger
            aria-label="Open menu"
            className="-ml-2 inline-flex size-11 items-center justify-center justify-self-start rounded-full text-foreground hover:bg-accent hover:text-primary"
          >
            <Menu className="size-[22px]" />
          </SheetTrigger>
          <PhoneBrand />
          <Link
            href={SUPPORT_HREF}
            className={supportClass + ' h-9 justify-self-end px-3.5 text-sm'}
          >
            Support
          </Link>
        </div>

        {/* Five topics are tight below xl: the mark alone at md, the name without its second line
            at lg, and the full brand and spacing from xl. */}
        <div className="mx-auto hidden h-[76px] max-w-7xl items-center gap-3 px-8 md:flex xl:gap-8">
          <Brand />

          <nav aria-label="Main" className="flex items-center whitespace-nowrap lg:gap-1">
            {NAV_ITEMS.map((item) => {
              if (item.soon) {
                return (
                  <span
                    key={item.href}
                    className="inline-flex h-11 items-center gap-1.5 px-2 text-sm font-medium text-muted-foreground lg:text-[15px] xl:px-3"
                  >
                    {item.label}
                    <ComingSoonInNav />
                  </span>
                )
              }
              const active = isActive(pathname, item.href)
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? 'page' : undefined}
                  data-label={item.label}
                  className={
                    // after: reserves bold width so links don't shift when one becomes active
                    'inline-flex h-11 flex-col items-center justify-center px-2 text-sm transition-colors lg:text-[15px] xl:px-3 ' +
                    'after:invisible after:h-0 after:overflow-hidden after:font-bold after:content-[attr(data-label)] ' +
                    'rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ' +
                    (active
                      ? 'font-bold text-foreground underline decoration-2 underline-offset-8'
                      : 'font-medium text-foreground hover:text-primary')
                  }
                >
                  {item.label}
                </Link>
              )
            })}
          </nav>

          <div className="flex-1" />

          <Link
            href={SUPPORT_HREF}
            className={supportClass + ' h-10 px-4 text-sm lg:px-5 lg:text-[15px]'}
          >
            Support
          </Link>
        </div>
      </header>

      <SheetContent
        id="site-menu"
        side="left"
        showCloseButton={false}
        className="gap-0 border-r-0 bg-background md:hidden data-[side=left]:w-full data-[side=left]:sm:max-w-none"
      >
        <SheetTitle className="sr-only">Menu</SheetTitle>
        <div className={phoneBar}>
          <SheetClose
            aria-label="Close menu"
            className="-ml-2 inline-flex size-11 items-center justify-center justify-self-start rounded-full text-foreground hover:bg-accent"
          >
            <X className="size-[22px]" />
          </SheetClose>
          <PhoneBrand onClick={() => setMenuOpen(false)} />
          <span aria-hidden />
        </div>
        <nav aria-label="Main" className="flex flex-col pt-2">
          {NAV_ITEMS.map((item) => {
            if (item.soon) {
              return (
                <span
                  key={item.href}
                  className="flex h-13 items-center gap-2 px-5 text-lg font-medium text-muted-foreground"
                >
                  {item.label}
                  <ComingSoon />
                </span>
              )
            }
            const active = isActive(pathname, item.href)
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? 'page' : undefined}
                onClick={() => setMenuOpen(false)}
                className={
                  'flex h-13 items-center px-5 text-lg ' +
                  (active
                    ? 'font-bold underline decoration-2 underline-offset-8'
                    : 'font-medium hover:text-primary')
                }
              >
                {item.label}
              </Link>
            )
          })}
        </nav>
        <div className="mt-auto px-5 pt-5 pb-safe">
          <Link
            href={SUPPORT_HREF}
            onClick={() => setMenuOpen(false)}
            className={supportClass + ' h-12 w-full text-base'}
          >
            Support the project
          </Link>
        </div>
      </SheetContent>
    </Sheet>
  )
}
