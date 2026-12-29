// `soon` marks a topic that is not ready yet. It shows as plain text with a "Coming soon"
// chip, not a link, so nobody lands on a page that is not there.
export type NavItem = { label: string; href: string; soon?: boolean }

// Five topics, no dropdowns.
export const NAV_ITEMS: NavItem[] = [
  { label: 'Elections', href: '/elections' },
  { label: 'Public Safety', href: '/public-safety' },
  { label: 'Population', href: '/population' },
  { label: 'Properties', href: '/properties' },
  { label: 'Government', href: '/government' },
]

// The footer goes one level below the header. The topics, with the police incidents under
// public safety, and then the pages about how the city is run.
export const EXPLORE_ITEMS: NavItem[] = [
  { label: 'Elections', href: '/elections' },
  { label: 'Public Safety', href: '/public-safety' },
  { label: 'Police Incidents', href: '/incidents' },
  { label: 'Population', href: '/population' },
  { label: 'Properties', href: '/properties' },
]

export const GOVERNMENT_ITEMS: NavItem[] = [
  { label: 'Elected Officials', href: '/government/officials' },
  { label: 'City Budget', href: '/government/budget' },
  { label: 'Board Meetings', href: '/government/meetings' },
  { label: 'City Staff', href: '/government/staff' },
]

export const ABOUT_ITEMS: NavItem[] = [
  { label: 'About the Data', href: '/about' },
  { label: 'AI Policy', href: '/ai-policy' },
  { label: 'Privacy', href: '/privacy' },
  { label: 'Terms', href: '/terms' },
]

// Under the footer's name: the ways to reach the project.
export const REACH_ITEMS: NavItem[] = [
  { label: 'Support the Project', href: '/support' },
  { label: 'Contact', href: '/contact' },
  { label: 'Request Data Removal', href: '/data-removal' },
]

// TODO: point at the real support destination (page or donation service).
export const SUPPORT_HREF = '/support'

export function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(href + '/')
}
