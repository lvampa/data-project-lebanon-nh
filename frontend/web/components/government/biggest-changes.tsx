import { ArrowDown, ArrowUp } from 'lucide-react'
import { ChartCard } from '@/components/elections/chart-parts'
import { describeChange, type Mover } from '@/lib/government/budget'

// The departments whose budget moved most in dollars. Each row has an arrow and a sign, so the
// direction never rests on color.
export function BiggestChanges({
  up,
  down,
  fromLabel,
  toLabel,
}: {
  up: Mover[]
  down: Mover[]
  fromLabel: string
  toLabel: string
}) {
  if (up.length === 0 && down.length === 0) return null
  return (
    <ChartCard title="Biggest Changes" sub={`In dollars, from ${fromLabel} to ${toLabel}.`}>
      <div className="grid gap-4 sm:grid-cols-2">
        <MoverList title="Increases" movers={up} icon="up" />
        <MoverList title="Decreases" movers={down} icon="down" />
      </div>
    </ChartCard>
  )
}

function MoverList({
  title,
  movers,
  icon,
}: {
  title: string
  movers: Mover[]
  icon: 'up' | 'down'
}) {
  const Icon = icon === 'up' ? ArrowUp : ArrowDown
  return (
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      {movers.length === 0 ? (
        <p className="text-sm text-muted-foreground">None.</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-2 p-0 pt-2">
          {movers.map((mover) => (
            <li key={mover.name} className="flex items-start gap-2 text-sm">
              <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
              <span>
                {mover.name}
                <span className="block tabular-nums text-muted-foreground">
                  {describeChange(mover.change)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
