import { House, ShieldCheck, Vote } from 'lucide-react'
import { type HeroSlide, type FeaturedItem } from '@/components/home'

// Placeholder copy until the real homepage text is written.

export const HERO_SLIDES: HeroSlide[] = [
  {
    eyebrow: 'Elections',
    title: 'How many Lebanon voters turn out, ward by ward',
    body: 'Turnout in every election since 2015 on a map of the three wards, and how the number of registered voters compares with the number of residents.',
    cta: { label: 'See turnout', href: '/elections' },
  },
  {
    eyebrow: 'Public safety',
    title: 'Lebanon police daily activity, mapped',
    body: 'Entries from logs are compiled, categorized, and placed on a map of the city.',
    cta: { label: 'View the logs', href: '/public-safety' },
  },
  {
    eyebrow: 'Properties',
    title: 'Sunt in culpa qui officia deserunt mollit anim',
    body: 'Nemo enim ipsam voluptatem quia voluptas sit aspernatur aut odit aut fugit, sed quia consequuntur magni dolores.',
    cta: { label: 'Amet elit', href: '/properties' },
  },
]

export const FEATURED_ITEMS: FeaturedItem[] = [
  {
    eyebrow: 'Elections',
    title: 'Turnout by ward, since 2015',
    description:
      'Ballots cast in every Lebanon election, and how registered voters compare with residents.',
    href: '/elections',
    icon: Vote,
  },
  {
    eyebrow: 'Public safety',
    title: 'Traffic Report 2026',
    description:
      'Traffic stops, crashes and driver complaints on each Lebanon road, busiest first.',
    href: '/public-safety?view=roads&kind=traffic',
    icon: ShieldCheck,
  },
  {
    eyebrow: 'Properties',
    title: 'Excepteur sint occaecat cupidatat non proident',
    description:
      'Sunt in culpa qui officia deserunt mollit anim id est laborum sed ut perspiciatis.',
    href: '/properties',
    icon: House,
  },
]

export const ABOUT_DATA = {
  title: 'Lorem ipsum dolor sit amet, consectetur adipiscing',
  body: 'Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco.',
  links: [
    { label: 'About the data', href: '/about' },
    { label: 'Support the project', href: '/support' },
  ],
  facts: [
    {
      label: '00,000 lorem',
      text: 'Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore.',
    },
    {
      label: '00+ ipsum',
      text: 'Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia.',
    },
    {
      label: '0,000+ dolor',
      text: 'Nemo enim ipsam voluptatem quia voluptas sit aspernatur aut odit aut fugit.',
    },
  ],
}
