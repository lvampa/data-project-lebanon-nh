'use client'
import { useState } from 'react'
import { Button } from '@project/ui/components/ui/button'
import { Slider } from '@project/ui/components/ui/slider'
import { GrowthChart } from '@/components/elections/growth-chart'
import { PopulationTile } from '@/components/elections/population-tile'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { popFor } from '@/lib/elections/population'
import { isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

const PRESETS = [
  { year: 2010, label: 'Since 2010' },
  { year: 2015, label: '10 years' },
  { year: 2020, label: 'Since 2020' },
  { year: 2023, label: 'Last 2 years' },
]

// How Lebanon has grown since a year the reader picks, and how registered voters compare with
// residents. The start year drives the headline, the sparkline and the growth chart.
export function PopulationSection({ data }: { data: ElectionsFile }) {
  const { population } = data
  const first = population.years[0]
  const last = population.years.at(-1)! - 1
  const [since, setSince] = useState(2020)
  const lebanon = popFor(population, 'Lebanon')
  const ticks = population.years.slice(0, -1)

  return (
    <section aria-labelledby="population-heading" className="flex flex-col gap-4">
      <div>
        <p className="eyebrow">Population</p>
        <h2 id="population-heading" className="mt-1.5 text-display-3">
          How Lebanon has grown
        </h2>
      </div>

      <div className="rounded-xl border border-border bg-card px-4.5 pt-3.5 pb-2">
        <div className="flex items-baseline justify-between text-base font-semibold">
          <label id="since-label">Growth since</label>
          <output className="tabular-nums text-primary" aria-live="polite">
            {since}
          </output>
        </div>
        <Slider
          aria-labelledby="since-label"
          className="my-3"
          min={first}
          max={last}
          step={1}
          value={[since]}
          onValueChange={(value) => setSince(Array.isArray(value) ? value[0] : value)}
        />
        <div
          aria-hidden
          className="flex justify-between px-0.5 text-xs tabular-nums text-muted-foreground"
        >
          {ticks.map((year) => (
            <span key={year}>{(year - first) % 2 === 0 ? `'${String(year).slice(2)}` : ''}</span>
          ))}
        </div>
        <div role="group" aria-label="Quick picks" className="mt-2.5 mb-1.5 flex flex-wrap gap-1.5">
          {PRESETS.map((preset) => (
            <Button
              key={preset.year}
              size="sm"
              variant={preset.year === since ? 'default' : 'outline'}
              aria-pressed={preset.year === since}
              onClick={() => setSince(preset.year)}
            >
              {preset.label}
            </Button>
          ))}
        </div>
      </div>

      <PopulationTile values={lebanon} years={population.years} since={since} />
      <GrowthChart population={population} since={since} />
      <RegisteredVsResidents population={population} elections={data.elections.filter(isCounted)} />

      <p className="max-w-prose text-sm text-muted-foreground">
        2010 to 2019 are the Census Bureau&apos;s intercensal estimates, revised to agree with the
        2020 Census. 2020 to 2025 are its vintage 2025 estimates. Together they make one series, so
        growth can be measured from any year. Source: U.S. Census Bureau, Population Estimates
        Program.
      </p>
    </section>
  )
}
