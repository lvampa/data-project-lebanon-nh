import { House, ShieldCheck, Vote } from 'lucide-react'
import { type HeroSlide, type FeaturedItem } from '@/components/home'

// Placeholder copy until the real homepage text is written.

export const HERO_SLIDES: HeroSlide[] = [
  {
    eyebrow: 'Elections',
    title: 'How Many Lebanon Voters Turn Out, Ward by Ward',
    body: 'Turnout in every election since 2015 on a map of the three wards.',
    cta: { label: 'See turnout', href: '/elections' },
  },
  {
    eyebrow: 'Public safety',
    title: 'A Year of Lebanon Police Calls, on One Map',
    body: 'Every entry in the police log, by type, on a map of the city.',
    cta: { label: 'See the map', href: '/public-safety' },
  },
  {
    eyebrow: 'Government',
    title: 'When the Boards Meet, and Where the Money Goes',
    body: 'Board meetings, the city budget and the staff directory.',
    cta: { label: 'See city government', href: '/government' },
  },
  {
    eyebrow: 'Properties',
    title: 'Every Parcel in Lebanon, by Address',
    body: 'Assessed values, sales, owners and the tax rate, from the city assessor.',
    cta: { label: 'Find a property', href: '/properties' },
  },
]

export const FEATURED_ITEMS: FeaturedItem[] = [
  {
    eyebrow: 'Elections',
    title: 'Full Election Data',
    description: 'Every race and ballot question since 2015, and how each one went.',
    href: '/elections#decided-heading',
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
    title: 'What Your Tax Rate Means',
    description: 'The rate, who it pays for, and an estimate for any assessed value.',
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
