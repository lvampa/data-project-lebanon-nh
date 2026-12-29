'use client'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select'
import { cn } from '../../lib/utils'

export interface FilterOption<Value extends string = string> {
  value: Value
  label: string
}

// A drop-down filter, sized for a column's header unless the class names say otherwise.
export function ColumnFilter<Value extends string = string>({
  label,
  options,
  value,
  onChange,
  className,
  contentClassName,
}: {
  label: string
  options: FilterOption<Value>[]
  value: Value
  onChange: (value: Value) => void
  className?: string
  contentClassName?: string
}) {
  return (
    <Select items={options} value={value} onValueChange={(next) => next && onChange(next as Value)}>
      <SelectTrigger
        size="sm"
        aria-label={label}
        className={cn('font-medium text-foreground', className)}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent alignItemWithTrigger={false} align="start" className={contentClassName}>
        {options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
