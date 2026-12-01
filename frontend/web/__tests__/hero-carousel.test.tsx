import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import { HeroCarousel, type HeroSlide } from '@/components/home'

const slides: HeroSlide[] = [
  {
    eyebrow: 'One',
    title: 'First slide',
    body: 'Body one',
    cta: { label: 'Go one', href: '/one' },
  },
  {
    eyebrow: 'Two',
    title: 'Second slide',
    body: 'Body two',
    cta: { label: 'Go two', href: '/two' },
  },
  {
    eyebrow: 'Three',
    title: 'Third slide',
    body: 'Body three',
    cta: { label: 'Go three', href: '/three' },
  },
]

function currentTitle() {
  return screen.getByRole('heading', { level: 2 }).textContent
}

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: reduce && query.includes('prefers-reduced-motion'),
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
}

describe('HeroCarousel', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('shows the first slide with its call to action', () => {
    render(<HeroCarousel slides={slides} />)
    expect(currentTitle()).toBe('First slide')
    expect(screen.getByRole('link', { name: 'Go one' })).toHaveAttribute('href', '/one')
    expect(screen.getByRole('group', { name: '1 of 3' })).toBeInTheDocument()
  })

  it('moves forward and back, wrapping at both ends', () => {
    render(<HeroCarousel slides={slides} />)
    fireEvent.click(screen.getByRole('button', { name: 'Previous slide' }))
    expect(currentTitle()).toBe('Third slide')
    fireEvent.click(screen.getByRole('button', { name: 'Next slide' }))
    fireEvent.click(screen.getByRole('button', { name: 'Next slide' }))
    expect(currentTitle()).toBe('Second slide')
  })

  it('advances on its own', () => {
    vi.useFakeTimers()
    render(<HeroCarousel slides={slides} interval={5000} />)
    act(() => vi.advanceTimersByTime(5000))
    expect(currentTitle()).toBe('Second slide')
  })

  it('stops advancing when paused', () => {
    vi.useFakeTimers()
    render(<HeroCarousel slides={slides} interval={5000} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pause rotation' }))
    act(() => vi.advanceTimersByTime(20000))
    expect(currentTitle()).toBe('First slide')
    expect(screen.getByRole('button', { name: 'Start rotation' })).toBeInTheDocument()
  })

  it('stops advancing while the pointer is over it', () => {
    vi.useFakeTimers()
    render(<HeroCarousel slides={slides} interval={5000} />)
    fireEvent.mouseEnter(screen.getByRole('region', { name: 'Highlights' }))
    act(() => vi.advanceTimersByTime(20000))
    expect(currentTitle()).toBe('First slide')
  })

  it('does not advance when the reader prefers reduced motion', () => {
    mockReducedMotion(true)
    vi.useFakeTimers()
    render(<HeroCarousel slides={slides} interval={5000} />)
    act(() => vi.advanceTimersByTime(20000))
    expect(currentTitle()).toBe('First slide')
    expect(screen.getByRole('button', { name: 'Start rotation' })).toBeInTheDocument()
  })

  it('announces slide changes only while not rotating', () => {
    render(<HeroCarousel slides={slides} />)
    const live = screen.getByRole('group', { name: '1 of 3' }).parentElement!
    expect(live).toHaveAttribute('aria-live', 'off')
    fireEvent.click(screen.getByRole('button', { name: 'Pause rotation' }))
    expect(live).toHaveAttribute('aria-live', 'polite')
  })
})

describe('HeroCarousel layout', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  function slideGroups(container: HTMLElement) {
    return [...container.querySelectorAll<HTMLElement>('[aria-roledescription="slide"]')]
  }

  it('puts every slide in one shared grid cell, so the hero keeps the tallest height', () => {
    const { container } = render(<HeroCarousel slides={slides} />)
    const groups = slideGroups(container)

    expect(groups).toHaveLength(3)
    expect(new Set(groups.map((group) => group.parentElement)).size).toBe(1)
    expect(groups[0].parentElement).toHaveClass('grid')
    for (const group of groups) expect(group).toHaveClass('col-start-1', 'row-start-1')
  })

  it('exposes only the showing slide, and keeps the others from taking focus or clicks', () => {
    const { container } = render(<HeroCarousel slides={slides} />)
    const [first, second, third] = slideGroups(container)

    expect(first).not.toHaveAttribute('aria-hidden', 'true')
    expect(first).not.toHaveAttribute('inert')
    for (const hidden of [second, third]) {
      expect(hidden).toHaveAttribute('aria-hidden', 'true')
      expect(hidden).toHaveAttribute('inert')
      expect(hidden).toHaveClass('invisible', 'opacity-0')
    }
    expect(screen.getAllByRole('heading', { level: 2 })).toHaveLength(1)
    expect(screen.getAllByRole('link', { name: /^Go / })).toHaveLength(1)
  })

  it('moves the exposed slide with the controls', () => {
    const { container } = render(<HeroCarousel slides={slides} />)

    fireEvent.click(screen.getByRole('button', { name: 'Next slide' }))

    const [first, second] = slideGroups(container)
    expect(first).toHaveAttribute('aria-hidden', 'true')
    expect(second).not.toHaveAttribute('aria-hidden', 'true')
    expect(currentTitle()).toBe('Second slide')
  })
})
