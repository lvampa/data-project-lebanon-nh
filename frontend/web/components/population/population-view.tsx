'use client'
import { useState, type ReactNode } from 'react'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { Slider } from '@project/ui/components/ui/slider'
import { CountChart } from '@/components/population/count-chart'
import { COLORS, GrowthChart } from '@/components/population/growth-chart'
import { PopulationTiles } from '@/components/population/population-tiles'
import type { Population } from '@/lib/population/population'
import { CENSUS_ESTIMATES } from '@/lib/population/source'

function PopulationHeader() {
  return (
    <header>
      <p className="eyebrow">Population</p>
      <h1 className="mt-1.5 text-display-2">Lebanon&apos;s Population</h1>
      <p className="mt-2 max-w-prose text-muted-foreground">
        Census Bureau estimates for each year since 2010.
      </p>
    </header>
  )
}

// The header over whatever stands for the figures, so the loaded and the waiting page match.
export function PopulationFrame({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col gap-12">
      <PopulationHeader />
      {children}
    </div>
  )
}

// Lebanon's population in the latest estimate year, and from a starting year the reader picks.
// The slider under the two charts drives both, and not the tiles above them.
export function PopulationView({ population }: { population: Population }) {
  const first = population.years[0]
  const latest = population.years.at(-1)!
  const last = latest - 1
  const [since, setSince] = useState(population.years.includes(2020) ? 2020 : first)
  const ticks = population.years.slice(0, -1)

  return (
    <PopulationFrame>
      <PopulationTiles population={population} />

      <section aria-labelledby="since-heading" className="flex flex-col gap-4">
        <h2 id="since-heading" className="text-display-3">
          Population Change by Year
        </h2>
        <div className="flex flex-col gap-6 rounded-xl border border-border bg-card p-4.5 shadow-md">
          <div className="flex flex-col gap-6">
            <CountChart population={population} since={since} />
            <GrowthChart population={population} since={since} />
          </div>
          <ul aria-label="Places" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
            {Object.entries(COLORS).map(([name, color]) => (
              <li key={name} className="flex items-center gap-1.5">
                <span aria-hidden className="size-2.5 rounded-full" style={{ background: color }} />
                {name}
              </li>
            ))}
          </ul>
          <div className="border-t border-border pt-4">
            <div className="flex items-baseline justify-between text-sm font-semibold">
              <label id="since-label">Start year</label>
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
                <span key={year}>
                  {(year - first) % 2 === 0 ? `'${String(year).slice(2)}` : ''}
                </span>
              ))}
            </div>
          </div>
        </div>

        <AboutTheseNumbers source={CENSUS_ESTIMATES} aboutHref="/about#population">
          <p className="mt-2">
            2010 to 2019 are the Census Bureau&apos;s intercensal estimates, revised to agree with
            the 2020 Census. 2020 to {latest} are its vintage {latest} estimates. Together they make
            one series, so growth can be measured from any year.
          </p>
        </AboutTheseNumbers>
      </section>
    </PopulationFrame>
  )
}
