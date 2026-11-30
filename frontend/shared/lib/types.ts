/** Types shared between web and admin packages. */
import type * as z from 'zod/mini'
import type { incidentSchema, typeStatSchema, weekdayStatSchema } from './schemas'

export type Incident = z.infer<typeof incidentSchema>
export type TypeStat = z.infer<typeof typeStatSchema>
export type WeekdayStat = z.infer<typeof weekdayStatSchema>
