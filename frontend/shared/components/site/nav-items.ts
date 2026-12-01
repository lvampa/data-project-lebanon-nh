// `soon` marks a topic that is not ready yet. It shows as plain text with a "Coming soon"
// chip, not a link, so nobody lands on a page that is not there.
export type NavItem = { label: string; href: string; soon?: boolean }

// Four topics, no dropdowns. Government holds budgets and meetings.
export const NAV_ITEMS: NavItem[] = [
  { label: 'Voter Info', href: '/elections', soon: true },
  { label: 'Public safety', href: '/public-safety' },
  { label: 'Properties', href: '/properties', soon: true },
  { label: 'Government', href: '/government', soon: true },
]

export const ABOUT_ITEMS: NavItem[] = [
  { label: 'About the data', href: '/about' },
  { label: 'AI policy', href: '/ai-policy' },
  { label: 'Privacy', href: '/privacy' },
  { label: 'Terms', href: '/terms' },
]

// Under the footer's name: the ways to reach the project.
export const REACH_ITEMS: NavItem[] = [
  { label: 'Support the project', href: '/support' },
  { label: 'Contact', href: '/contact' },
  { label: 'Request data removal', href: '/data-removal' },
]

// TODO: point at the real support destination (page or donation service).
export const SUPPORT_HREF = '/support'

export function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(href + '/')
}
