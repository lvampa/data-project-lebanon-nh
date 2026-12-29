// A quick glide to a heading, in place of the browser's jump or its slower smooth scroll. It
// stops where the heading's own scroll margin says, and jumps straight there for a reader who
// asks for less motion.
const DURATION_MS = 300

const easeOut = (t: number) => 1 - (1 - t) ** 3

export function scrollToSection(id: string): boolean {
  const target = document.getElementById(id)
  if (!target) return false
  const margin = parseFloat(getComputedStyle(target).scrollMarginTop) || 0
  const from = window.scrollY
  const to = from + target.getBoundingClientRect().top - margin
  history.pushState(null, '', `#${id}`)
  // The link's own jump is cancelled, so move focus as it would, for the next Tab to land in
  // the section.
  if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1')
  target.focus({ preventScroll: true })

  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    window.scrollTo(0, to)
    return true
  }
  // Timed from the first frame, on the frame clock, which need not match performance.now().
  let start: number | null = null
  const step = (now: number) => {
    start ??= now
    const t = Math.min(1, (now - start) / DURATION_MS)
    window.scrollTo(0, from + (to - from) * easeOut(t))
    if (t < 1) requestAnimationFrame(step)
  }
  requestAnimationFrame(step)
  return true
}
