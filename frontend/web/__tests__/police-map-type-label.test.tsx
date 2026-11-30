import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { TypeLabel } from '@/components/police-map/labels'

describe('TypeLabel', () => {
  it('shows the plain name with no hover, abbreviation or note about the log', () => {
    // A placeholder, not a real log type.
    const { container } = render(<TypeLabel type="EXAMPLE RAW TYPE" />)

    expect(container).toHaveTextContent('Example raw type')
    expect(container.querySelector('[title]')).toBeNull()
    expect(container.querySelector('abbr')).toBeNull()
    expect(container).not.toHaveTextContent(/logged as|EXAMPLE RAW TYPE/)
  })

  it('shows a type with a plain name by that name only', () => {
    const { container } = render(<TypeLabel type="Motor Vehicle Stop" />)

    expect(container).toHaveTextContent(/^Traffic stop$/)
    expect(container.querySelector('[title], abbr, .sr-only')).toBeNull()
  })

  it('says unknown for no type', () => {
    const { container } = render(<TypeLabel type={null} />)

    expect(container).toHaveTextContent('Unknown')
  })
})
