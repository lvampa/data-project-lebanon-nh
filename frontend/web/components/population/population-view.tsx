'use client'
import { useState, type ReactNode } from 'react'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { Slider } from '@project/ui/components/ui/slider'
import { CountChart } from '@/components/population/count-chart'
import { COLORS, GrowthChart } from '@/components/population/growth-chart'
import { PopulationTiles } from '@/components/population/population-tiles'
import type { Population } from '@/lib/population/population'
import { CENSUS_ESTIMATES } from '@/lib/population/source'
import { PageHeader } from '@/components/page-header'
import { PageSection } from '@/components/page-section'
import { Panel } from '@/components/panel'

function PopulationHeader() {
  return (
    <PageHeader
      eyebrow="Population"
      title="Lebanon's Population"
      lede="Census Bureau estimates for each year since 2010."
    />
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

      <PageSection id="since-heading" title="Population Change by Year">
        <Panel className="flex flex-col gap-6 p-4.5">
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
        </Panel>

        <AboutTheseNumbers source={CENSUS_ESTIMATES} aboutHref="/about#population">
          <p className="mt-2">
            2010 to 2019 are the Census Bureau&apos;s intercensal estimates, revised to agree with
            the 2020 Census. 2020 to {latest} are its vintage {latest} estimates. Together they make
            one series, so growth can be measured from any year.
          </p>
        </AboutTheseNumbers>
      </PageSection>
    </PopulationFrame>
  )
}
