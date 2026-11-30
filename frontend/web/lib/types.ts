import type * as z from 'zod/mini'
import type {
  addressSchema,
  hourStatSchema,
  placeCallSchema,
  placeCardSchema,
  propertySchema,
  staffMemberSchema,
  statsSchema,
} from '@project/ui/lib/schemas'

export type { Incident, TypeStat, WeekdayStat } from '@project/ui/lib/types'

export type HourStat = z.infer<typeof hourStatSchema>
export type StatsData = z.infer<typeof statsSchema>
export type Address = z.infer<typeof addressSchema>
export type PlaceCall = z.infer<typeof placeCallSchema>
export type PlaceCard = z.infer<typeof placeCardSchema>
export type StaffMember = z.infer<typeof staffMemberSchema>
export type PropertyRecord = z.infer<typeof propertySchema>
