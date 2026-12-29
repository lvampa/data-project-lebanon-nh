import { count } from '@/lib/elections/turnout'
import { GROWTH_FROM, changeFor, popFor, type Population } from '@/lib/population/population'
import { CENSUS_ESTIMATES } from '@/lib/population/source'
import { PopulationTile } from './population-tile'

// The color of a sign. Only the sign is colored, and it is real text, so the direction never
// rests on color.
const SIGN_COLOR = { '+': 'text-success', '−': 'text-destructive' }

// A change with its sign. One that rounds to zero is "0", with no sign.
function Signed({ value, digits = 0 }: { value: number; digits?: number }) {
  const size = Number(Math.abs(value).toFixed(digits))
  if (size === 0) return '0'
  const sign = value > 0 ? '+' : '−'
  return (
    <>
      <span className={SIGN_COLOR[sign]}>{sign}</span>
      {size.toLocaleString('en-US', { minimumFractionDigits: digits })}
    </>
  )
}

// Lebanon's change in people between two years, and the percent beside New Hampshire's.
function ChangeTile({
  population,
  from,
  to,
}: {
  population: Population
  from: number
  to: number
}) {
  const lebanon = changeFor(population, 'Lebanon', from, to)
  const state = changeFor(population, 'New Hampshire', from, to)
  if (!lebanon) return null
  return (
    <PopulationTile
      title={`Population Change, ${from} to ${to}`}
      value={<Signed value={lebanon.count} />}
    >
      <Signed value={lebanon.percent} digits={1} />%
      {state && (
        <>
          . New Hampshire: <Signed value={state.percent} digits={1} />%
        </>
      )}
    </PopulationTile>
  )
}

// The latest figures, whatever year the slider below is on. A figure whose years are not in the
// file leaves its tile out.
export function PopulationTiles({ population }: { population: Population }) {
  const latest = population.years.at(-1)!
  const total = popFor(population, 'Lebanon').at(-1)!
  const stateTotal = popFor(population, 'New Hampshire').at(-1)

  return (
    <div className="flex flex-col gap-2">
      <div className="grid gap-4 md:grid-cols-2">
        <PopulationTile title={`Total Population, ${latest}`} value={count(total)}>
          {stateTotal !== undefined && `New Hampshire: ${count(stateTotal)}`}
        </PopulationTile>
        <ChangeTile population={population} from={GROWTH_FROM} to={latest} />
      </div>
      <p className="text-sm text-muted-foreground">
        Estimates for July 1 of each year.{' '}
        {`Estimates for ${latest + 1} are expected in mid-${latest + 2}.`} Source:{' '}
        <a href={CENSUS_ESTIMATES.href} className="underline underline-offset-4 hover:no-underline">
          {CENSUS_ESTIMATES.name}
        </a>
        .
      </p>
    </div>
  )
}
