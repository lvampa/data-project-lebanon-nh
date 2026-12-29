import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ParcelPage } from '@/components/properties/parcel-page'
import { ParcelNotFound } from '@/components/properties/parcel-view'
import { PropertiesView } from '@/components/properties/properties-view'
import { PropertySearch } from '@/components/properties/property-search'
import { TaxFigures, TaxSection } from '@/components/properties/tax-section'
import {
  parcelDetailSchema,
  propertiesSummarySchema,
  propertyIndexSchema,
  zonesFileSchema,
} from '@project/ui/lib/schemas'
import {
  latestRate,
  parcelFile,
  searchByAddress,
  taxEstimate,
  typeLabel,
} from '@/lib/properties/format'
import type { ParcelDetail } from '@/lib/properties/types'
import { INDEX, PARCEL, SUMMARY, ZONES } from './properties-fixture'

const replace = vi.fn()
let currentQuery = ''
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace }),
  usePathname: () => '/properties',
  useSearchParams: () => new URLSearchParams(currentQuery),
}))

vi.mock('@/components/use-data-file', () => ({
  useDataFile: (file: string) => ({
    status: 'ready',
    reload: () => {},
    data: file.endsWith('index.json') ? INDEX : SUMMARY,
  }),
}))

describe('search', () => {
  it('matches every word of the address, in any order, and never the owner', () => {
    expect(searchByAddress(INDEX, 'example 12').map((r) => r.mblu)).toEqual(['00/00/000//'])
    expect(searchByAddress(INDEX, '  EXAMPLE st ')).toHaveLength(2)
    expect(searchByAddress(INDEX, 'Owner A')).toEqual([])
    expect(searchByAddress(INDEX, '')).toEqual([])
  })

  it('lists matches with a plain type label and a link to the parcel', async () => {
    const user = userEvent.setup()
    render(<PropertySearch rows={INDEX} />)

    await user.type(screen.getByRole('searchbox', { name: 'Search by address' }), 'example')

    const link = screen.getByRole('link', { name: '12 Example St' })
    expect(link).toHaveAttribute('href', '/properties/parcel?id=00%2F00%2F000%2F%2F')
    expect(screen.getAllByText('Single-family home')).toHaveLength(2)
    expect(screen.queryByText('ONE FAM')).not.toBeInTheDocument()
    expect(screen.getByText('$469,700')).toBeInTheDocument()
  })

  it('says so when nothing matches, and shows nothing before anyone types', async () => {
    const user = userEvent.setup()
    render(<PropertySearch rows={INDEX} />)
    expect(screen.queryByRole('status')).not.toBeInTheDocument()

    await user.type(screen.getByRole('searchbox'), 'zzz')

    expect(
      screen.getByText('No property matches that address. Try the street name alone.'),
    ).toBeInTheDocument()
  })
})

describe('the search text in the address', () => {
  it('writes the text to ?q= as it is typed, and starts from it', async () => {
    const user = userEvent.setup()
    render(<PropertySearch rows={INDEX} />)

    await user.type(screen.getByRole('searchbox'), 'ex')

    expect(replace).toHaveBeenLastCalledWith('/properties?q=ex', { scroll: false })
    currentQuery = 'q=sample'
    render(<PropertySearch rows={INDEX} />)
    expect(screen.getAllByRole('searchbox').at(-1)).toHaveValue('sample')
    expect(screen.getByRole('link', { name: '3 Sample Ave' })).toBeInTheDocument()
    currentQuery = ''
  })
})

describe('the file schemas', () => {
  it('accept the placeholder files, and reject a parcel missing a field', () => {
    expect(propertyIndexSchema.safeParse(INDEX).success).toBe(true)
    expect(propertiesSummarySchema.safeParse(SUMMARY).success).toBe(true)
    expect(parcelDetailSchema.safeParse(PARCEL).success).toBe(true)
    expect(zonesFileSchema.safeParse(ZONES).success).toBe(true)
    expect(parcelDetailSchema.safeParse({ ...PARCEL, assessed: undefined }).success).toBe(false)
  })
})

describe('labels and files', () => {
  it('turns the assessor codes into plain labels and leaves a missing one out', () => {
    expect(typeLabel('ONE FAM')).toBe('Single-family home')
    expect(typeLabel('COMM BLDG')).toBe('Commercial bldg')
    expect(typeLabel(null)).toBeNull()
  })

  it('names the parcel file from the MBLU, keeping empty parts distinct', () => {
    expect(parcelFile('00/00/000//')).toBe('properties/00-00-000--.json')
  })
})

describe('the tax estimate', () => {
  it('is the value over $1,000 times the rate, to the dollar', () => {
    expect(taxEstimate(469700, 22.16)).toBe(10409)
    expect(taxEstimate(100000, 22.16)).toBe(2216)
    expect(taxEstimate(100, 22.16)).toBe(2)
  })

  it('starts at the median, uses the latest year, and follows the value typed', async () => {
    const user = userEvent.setup()
    render(<TaxFigures summary={SUMMARY} rate={latestRate(SUMMARY.tax_rates)!} />)

    expect(screen.getByText('About $10,409 a year at the 2026 rate.')).toBeInTheDocument()
    expect(screen.getByText('$22.16')).toBeInTheDocument()

    const input = screen.getByRole('textbox', { name: 'Assessed value' })
    await user.clear(input)
    await user.type(input, '200,000')
    expect(screen.getByText('About $4,432 a year at the 2026 rate.')).toBeInTheDocument()

    await user.clear(input)
    await user.type(input, '$200,000.50')
    expect(screen.getByText('About $4,432 a year at the 2026 rate.')).toBeInTheDocument()

    await user.clear(input)
    expect(screen.getByText('Type a value to see an estimate.')).toBeInTheDocument()
  })
})

describe('the tax rate by part', () => {
  it('writes each part as dollars, like the total', () => {
    render(<TaxFigures summary={SUMMARY} rate={latestRate(SUMMARY.tax_rates)!} />)
    const rate = latestRate(SUMMARY.tax_rates)!
    const legend = screen.getByText('Local school').closest('ul')!
    expect(
      within(legend)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      `City $${rate.city.toFixed(2)}`,
      `Local school $${rate.local_school.toFixed(2)}`,
      `State school $${rate.state_school.toFixed(2)}`,
      `County $${rate.county.toFixed(2)}`,
    ])
  })
})

describe('the tax section', () => {
  const heading = () => screen.getByRole('heading', { name: 'Your Tax Bill' })

  it('has its heading and a loader while the summary is on the way', () => {
    const { container } = render(<TaxSection summary={{ status: 'loading' }} />)

    expect(heading()).toBeInTheDocument()
    expect(container.querySelector('[aria-busy="true"]')).toBeInTheDocument()
  })

  it('keeps its heading and says so when no rate is published', () => {
    const summary = { ...SUMMARY, tax_rates: [] }
    render(<TaxSection summary={{ status: 'ready', data: summary, reload: () => {} }} />)

    expect(heading()).toBeInTheDocument()
    expect(screen.getByText('No tax rates are published yet.')).toBeInTheDocument()
  })

  it('keeps its heading and offers to try again when the summary fails', async () => {
    const retry = vi.fn()
    render(<TaxSection summary={{ status: 'error', retry }} />)

    await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }))

    expect(heading()).toBeInTheDocument()
    expect(retry).toHaveBeenCalledOnce()
  })
})

describe('the town page', () => {
  it('has the headline, every section, a fold-out for each figure, and the sample label once', () => {
    render(<PropertiesView />)

    expect(
      screen.getByRole('heading', { level: 1, name: "Lebanon's Land and Buildings" }),
    ).toBeVisible()
    expect(screen.getByText('$469,700')).toBeInTheDocument()
    expect(
      screen.getByText(/Up 37% from 2024, after the city revalued every property/),
    ).toBeInTheDocument()
    for (const name of [
      'Find a Property',
      'Your Tax Bill',
      'How Assessments Compare with Sale Prices',
      'What Homes Sell For',
      'Who Owns Lebanon',
      'Land Use',
      "What's Being Built",
    ]) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(screen.getAllByText('Sample data')).toHaveLength(1)
    const about = screen.getAllByText('About these numbers').map((s) => s.closest('details')!)
    expect(about).toHaveLength(7)
    for (const details of about) {
      expect(within(details).getByRole('link', { name: 'More about this data' })).toHaveAttribute(
        'href',
        '/about#properties',
      )
    }
  })
})

describe('the parcel page', () => {
  const page = (parcel: ParcelDetail = PARCEL) =>
    render(<ParcelPage parcel={parcel} summary={SUMMARY} zones={ZONES} />)

  it('shows the figures, the owner by town and state, and the read date', () => {
    page()

    expect(screen.getByRole('heading', { level: 1, name: '12 Example St' })).toBeInTheDocument()
    expect(screen.getByText('Single-family home · R3 zone · Neighborhood 40')).toBeInTheDocument()
    expect(screen.getByText('Assessed 2025').closest('[data-slot="card"]')).toHaveTextContent(
      '$469,700',
    )
    expect(screen.getByText('$10,409')).toBeInTheDocument()
    expect(screen.getByText('Last Sale').closest('[data-slot="card"]')).toHaveTextContent(
      '$455,000',
    )
    expect(screen.getByText('Last Sale').closest('[data-slot="card"]')).toHaveTextContent(
      'Jun 2021',
    )
    expect(screen.getByText('Mailing address: in Lebanon')).toBeInTheDocument()
    expect(screen.getByText(/read on November 23, 2026/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'City assessor record' })).toBeInTheDocument()
    expect(screen.getByText('Lebanon revalued every property in 2025.')).toBeInTheDocument()
    expect(screen.getByText('Transfer, no sale price')).toBeInTheDocument()
  })

  it.each([
    [{ in_town: false, state: 'NH' }, 'Mailing address: elsewhere in NH'],
    [{ in_town: false, state: 'MA' }, 'Mailing address: out of state (MA)'],
    [{ in_town: false, state: null }, 'Mailing address: outside Lebanon'],
  ])('says where the mail goes by ZIP code, never a street or town: %j', (mailing, text) => {
    page({ ...PARCEL, mailing })

    expect(screen.getByText(text)).toBeInTheDocument()
  })

  it('hides a tile whose figure is missing, and never shows a dash', () => {
    page({
      ...PARCEL,
      year_built: null,
      sales: [],
      owner: null,
      mailing: null,
      acres: null,
      building_sqft: null,
      bedrooms: null,
      bathrooms: null,
      features: [],
      neighborhood: null,
      assessed: { year: 2025, land: null, building: null, total: 469700 },
    })

    expect(screen.queryByText('Built')).not.toBeInTheDocument()
    expect(screen.queryByText('Last Sale')).not.toBeInTheDocument()
    expect(screen.queryByText('Owner')).not.toBeInTheDocument()
    expect(screen.queryByText('Land and Building')).not.toBeInTheDocument()
    expect(screen.queryByText(/land \$/)).not.toBeInTheDocument()
    expect(screen.getByText('Assessed 2025')).toBeInTheDocument()
    expect(screen.queryAllByText(/^[-\u2013\u2014]$/)).toHaveLength(0)
  })

  it('says so when there are no sales', () => {
    page({ ...PARCEL, sales: [] })

    expect(screen.getByText('No sales on record.')).toBeInTheDocument()
  })

  it('labels each stub block as sample data, and leaves the label off real data', () => {
    page({
      ...PARCEL,
      permits: { stub: true, rows: [] },
      flood: {
        stub: true,
        in_sfha: true,
        zones: ['AE'],
        share_of_lot: 0.3,
        source_date: '2026-01-01',
      },
      board_mentions: {
        stub: true,
        rows: [
          {
            date: '2026-03-10',
            board: 'Planning Board',
            kind: 'Agenda',
            title: 'Site plan review',
            url: 'https://example.org/doc/1',
          },
        ],
      },
      owner_company: {
        stub: true,
        name: 'EXAMPLE HOLDINGS LLC',
        status: 'Good Standing',
        formed: '2014-05-01',
        state_record_url: 'https://example.org/business/1',
        other_parcels: 4,
      },
    })

    expect(screen.getByText('No permits on file since 2015.')).toBeInTheDocument()
    expect(screen.getByText(/Zone AE/)).toBeInTheDocument()
    expect(screen.getByText('This is not a flood insurance determination.')).toBeInTheDocument()
    // Permits, flood, boards, the company, and the zone from zones.json.
    expect(screen.getAllByText('Sample data')).toHaveLength(5)
  })

  it('shows no sample label on a parcel with only real data', () => {
    render(<ParcelPage parcel={PARCEL} summary={SUMMARY} zones={null} />)

    expect(screen.queryByText('Sample data')).not.toBeInTheDocument()
  })

  it('shows no permit, flood or board section when the file has no such block', () => {
    page()

    for (const name of ['Permits', 'Flood Zone', 'Before the Boards']) {
      expect(screen.queryByRole('heading', { name })).not.toBeInTheDocument()
    }
  })
})

describe('a parcel that is not found', () => {
  it('says so and offers the address search', () => {
    render(<ParcelNotFound rows={INDEX} />)

    expect(screen.getByRole('heading', { name: 'No parcel with that ID' })).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: 'Search by address' })).toBeInTheDocument()
  })

  it('still says so when the index did not load, without a search box', () => {
    render(<ParcelNotFound rows={null} />)

    expect(screen.getByRole('heading', { name: 'No parcel with that ID' })).toBeInTheDocument()
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument()
  })
})
