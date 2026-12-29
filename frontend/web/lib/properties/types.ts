// The files the export will write under properties/, as types. They are inferred from the
// schemas in shared/lib/schemas.ts, so a field is described once.
import type * as z from 'zod/mini'
import type {
  ownerRowSchema,
  parcelDetailSchema,
  permitSchema,
  priceSeriesSchema,
  permitsByYearSchema,
  propertiesSummarySchema,
  propertyIndexRowSchema,
  saleSchema,
  taxRateSchema,
  zonesFileSchema,
} from '@project/ui/lib/schemas'

export type PropertyIndexRow = z.infer<typeof propertyIndexRowSchema>
export type TaxRate = z.infer<typeof taxRateSchema>
export type OwnerRow = z.infer<typeof ownerRowSchema>
export type PropertiesSummary = z.infer<typeof propertiesSummarySchema>
export type SaleFilter = keyof PropertiesSummary['sales']
export type PriceSeries = z.infer<typeof priceSeriesSchema>
export type Permit = z.infer<typeof permitSchema>
export type Sale = z.infer<typeof saleSchema>
export type ParcelDetail = z.infer<typeof parcelDetailSchema>
export type ZonesFile = z.infer<typeof zonesFileSchema>
export type PermitsByYear = z.infer<typeof permitsByYearSchema>
