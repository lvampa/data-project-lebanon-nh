'use client'
import { useState } from 'react'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { Slider } from '@project/ui/components/ui/slider'
import { CountChart } from '@/components/population/count-chart'
import { GrowthChart } from '@/components/population/growth-chart'
import { PopulationTile } from '@/components/population/population-tile'
import { popFor, type Population } from '@/lib/population/population'

// Lebanon's population today, and from a starting year the reader picks. The slider drives both
// charts, and not the total above it.
export function PopulationView({ population }: { population: Population }) {
  const first = population.years[0]
  const last = population.years.at(-1)! - 1
  const [since, setSince] = useState(2020)
  const lebanon = popFor(population, 'Lebanon')
  const ticks = population.years.slice(0, -1)

  return (
    <div className="flex flex-col gap-12">
      <header>
        <p className="eyebrow">Population</p>
        <h1 className="mt-1.5 text-display-2">Lebanon&apos;s population</h1>
      </header>

      <PopulationTile total={lebanon.at(-1)!} year={population.years.at(-1)!} />

      <section aria-label="Growth since a chosen year" className="flex flex-col gap-4">
        <div className="rounded-xl border border-border bg-card px-4.5 py-3.5">
          <div className="flex items-baseline justify-between text-base font-semibold">
            <label id="since-label">Growth since</label>
            <output className="tabular-nums text-primary" aria-live="polite">
              {since}
            </output>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">Drag to pick a starting year.</p>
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
        </div>

        <CountChart values={lebanon} years={population.years} since={since} />
        <GrowthChart population={population} since={since} />

        <AboutTheseNumbers
          source={{
            name: 'U.S. Census Bureau, Population Estimates Program',
            href: 'https://www.census.gov/programs-surveys/popest.html',
          }}
          aboutHref="/about#population"
        >
          <p className="mt-2">
            2010 to 2019 are the Census Bureau&apos;s intercensal estimates, revised to agree with
            the 2020 Census. 2020 to 2025 are its vintage 2025 estimates. Together they make one
            series, so growth can be measured from any year.
          </p>
        </AboutTheseNumbers>
      </section>
    </div>
  )
}
