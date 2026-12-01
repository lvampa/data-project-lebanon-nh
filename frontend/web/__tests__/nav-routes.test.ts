import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
// The shared package exports only its .tsx components, so the nav list is read by path.
import {
  ABOUT_ITEMS,
  NAV_ITEMS,
  REACH_ITEMS,
  SUPPORT_HREF,
} from '../../shared/components/site/nav-items'

const APP = join(__dirname, '..', 'app')

describe('the site nav', () => {
  // The nav pointed at /public-safety while the page lived at /map, so the link 404ed.
  it('links every ready topic to a page that exists', () => {
    const hrefs = [...NAV_ITEMS, ...ABOUT_ITEMS, ...REACH_ITEMS]
      .filter((item) => !item.soon)
      .map((item) => item.href)
    const missing = [...new Set([...hrefs, SUPPORT_HREF])].filter(
      (href) => !['page.tsx', 'page.mdx'].some((page) => existsSync(join(APP, href, page))),
    )
    expect(missing).toEqual([])
  })
})
