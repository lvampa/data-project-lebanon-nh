import { ShieldCheck, Users, Vote } from 'lucide-react'
import { type HeroSlide, type FeaturedItem } from '@/components/home'

// Government and Properties are left off the home page until their pages are done.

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
    eyebrow: 'Population',
    title: 'How Lebanon Has Grown',
    description: "Lebanon's population each year since 2015, from Census estimates.",
    href: '/population',
    icon: Users,
  },
]

export const ABOUT_DATA = {
  title: "Lebanon's Public Records, Made Readable",
  body: "Lebanon publishes its police log, election results, budgets and board meetings, but they're spread across PDFs, spreadsheets and city web pages. This project gathers them in one place and turns them into plain pages, counts and maps. It's a free, noncommercial project run by a volunteer, and it isn't part of the City of Lebanon.",
  links: [
    { label: 'About the data', href: '/about' },
    { label: 'Support the project', href: '/support' },
  ],
  facts: [
    {
      label: '29,000+ police calls',
      text: "Every entry in the city's police log from the last year, by type and on a map.",
    },
    {
      label: '27 elections',
      text: 'Every city, school and state election since 2015, with turnout by ward.',
    },
    {
      label: '550+ races and questions',
      text: 'Every race and ballot question since 2015, and how each one went.',
    },
  ],
}
