import { monthDay } from './dates'

export const count = (n: number): string => n.toLocaleString('en-US')

export const percent = (share: number): string => (share * 100).toFixed(1) + '%'

// "$1,234", or "−$1,234" with a true minus sign.
export const dollars = (value: number): string =>
  `${value < 0 ? '−' : ''}$${count(Math.round(Math.abs(value)))}`

export const signed = (value: number, digits = 1): string =>
  (value >= 0 ? '+' : '−') + Math.abs(value).toFixed(digits)

// "December 28, 2026" from "2026-12-28". The text is read as it is, so no zone can shift it.
export const longDate = (date: string): string => `${monthDay(date)}, ${date.slice(0, 4)}`
