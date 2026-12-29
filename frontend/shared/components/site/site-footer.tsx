import Link from 'next/link'
import { ComingSoon } from './coming-soon'
import { LogoMark } from './logo-mark'
import { buttonVariants } from '../ui/button'
import { cn } from '../../lib/utils'
import {
  ABOUT_ITEMS,
  EXPLORE_ITEMS,
  GOVERNMENT_ITEMS,
  REACH_ITEMS,
  type NavItem,
} from './nav-items'

function Column({ title, items }: { title: string; items: NavItem[] }) {
  return (
    <nav aria-label={title} className="flex flex-col gap-2.5">
      <h2 className="font-mono text-xs font-medium uppercase tracking-[0.08em] text-brand-foreground/70">
        {title}
      </h2>
      <Links items={items} />
    </nav>
  )
}

function Links({ items }: { items: NavItem[] }) {
  return items.map((item) =>
    item.soon ? (
      <span
        key={item.href + item.label}
        className="flex items-center gap-2 text-[15px] leading-[22px] text-brand-foreground/70"
      >
        {item.label}
        <ComingSoon onBrand />
      </span>
    ) : (
      <Link
        key={item.href + item.label}
        href={item.href}
        className="text-[15px] leading-[22px] text-brand-foreground/90 underline-offset-4 hover:text-brand-foreground hover:underline"
      >
        {item.label}
      </Link>
    ),
  )
}

export function SiteFooter() {
  return (
    <footer className="mt-16 bg-brand text-brand-foreground md:mt-24">
      <section
        aria-labelledby="footer-callout-heading"
        className="mx-auto flex max-w-7xl flex-col items-start gap-8 px-5 py-16 md:px-8 md:py-24"
      >
        <div className="flex items-center gap-3">
          <LogoMark size={48} strokeWidth={5.2} />
          <span className="text-xl font-semibold">Lebanon Data Project</span>
        </div>
        <h2 id="footer-callout-heading" className="max-w-5xl text-pretty text-display-2">
          The Lebanon Data Project makes the public records of Lebanon, New Hampshire easy to read.
        </h2>
        <Link href="/about" className={cn(buttonVariants({ variant: 'highlight', size: 'pill' }))}>
          About the data
        </Link>
      </section>
      <div className="mx-auto max-w-7xl px-5 md:px-8">
        <div className="border-t border-brand-foreground/15" />
      </div>
      <div className="mx-auto flex max-w-7xl flex-col gap-10 px-5 pt-10 pb-8 md:px-8 md:pt-14 md:pb-10">
        <div className="grid grid-cols-2 gap-8 md:grid-cols-4 md:gap-12">
          <Column title="Explore" items={EXPLORE_ITEMS} />
          <Column title="Government" items={GOVERNMENT_ITEMS} />
          <Column title="Get Involved" items={REACH_ITEMS} />
          <Column title="About" items={ABOUT_ITEMS} />
        </div>
        <div className="flex flex-wrap justify-between gap-2 border-t border-brand-foreground/15 pt-6 text-[13px] leading-[18px] text-brand-foreground/70">
          {/* Confirm this disclaimer is accurate before launch. */}
          <span>An independent project. Not affiliated with the City of Lebanon.</span>
          <span>© {new Date().getFullYear()} Lebanon Data Project</span>
        </div>
      </div>
    </footer>
  )
}
