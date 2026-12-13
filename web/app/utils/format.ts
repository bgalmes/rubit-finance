// Display formatting. The API sends Decimals as strings; converting to number
// here is for display only, all maths happens in the API.

export const NOT_AVAILABLE = '—'

type Numeric = string | number | null | undefined

const eurFormatter = new Intl.NumberFormat('en', { style: 'currency', currency: 'EUR' })
// Dates come as ISO `YYYY-MM-DD`; formatting in UTC keeps them on the same day everywhere.
const monthFormatter = new Intl.DateTimeFormat('en', {
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})
const dateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})
const percentFormatter = new Intl.NumberFormat('en', {
  style: 'percent',
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
})

function toNumber(value: Numeric): number | null {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

/** `"843.21"` → `"€843.21"`; missing values → `"—"`. */
export function formatEUR(value: Numeric): string {
  const n = toNumber(value)
  return n === null ? NOT_AVAILABLE : eurFormatter.format(n)
}

/** Percentage points: `"80"` → `"80.00%"`, `"3.125"` → `"3.125%"`; missing values → `"—"`. */
export function formatPercent(value: Numeric): string {
  const n = toNumber(value)
  return n === null ? NOT_AVAILABLE : percentFormatter.format(n / 100)
}

function toDate(value: string | null | undefined): Date | null {
  if (!value) return null
  const date = new Date(`${value}T00:00:00Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

/** `"2027-03-01"` → `"Mar 2027"`; missing values → `"—"`. */
export function formatMonth(value: string | null | undefined): string {
  const date = toDate(value)
  return date === null ? NOT_AVAILABLE : monthFormatter.format(date)
}

/** `"2027-03-15"` → `"15 Mar 2027"`; missing values → `"—"`. */
export function formatDate(value: string | null | undefined): string {
  const date = toDate(value)
  return date === null ? NOT_AVAILABLE : dateFormatter.format(date)
}

const moneyFormatters = new Map<string, Intl.NumberFormat>()
const signedEurFormatter = new Intl.NumberFormat('en', {
  style: 'currency',
  currency: 'EUR',
  signDisplay: 'exceptZero',
})
const signedPercentFormatter = new Intl.NumberFormat('en', {
  style: 'percent',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
})
const sharesFormatter = new Intl.NumberFormat('en', { maximumFractionDigits: 10 })
const dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

function moneyFormatter(currency: string): Intl.NumberFormat {
  let formatter = moneyFormatters.get(currency)
  if (!formatter) {
    try {
      formatter = new Intl.NumberFormat('en', {
        style: 'currency',
        currency,
        maximumFractionDigits: 4,
      })
    }
    catch {
      // Not an ISO 4217 code: show the number followed by the code.
      formatter = new Intl.NumberFormat('en', { maximumFractionDigits: 4 })
    }
    moneyFormatters.set(currency, formatter)
  }
  return formatter
}

/** An amount in any currency: `("231.4", "USD")` → `"$231.40"`; missing values → `"—"`. */
export function formatMoney(value: Numeric, currency: string): string {
  const n = toNumber(value)
  if (n === null) return NOT_AVAILABLE
  const formatter = moneyFormatter(currency)
  const text = formatter.format(n)
  return formatter.resolvedOptions().style === 'currency' ? text : `${text} ${currency}`
}

/** A change in euros: `"12.3"` → `"+€12.30"`, `"-4"` → `"-€4.00"`; missing values → `"—"`. */
export function formatSignedEUR(value: Numeric): string {
  const n = toNumber(value)
  return n === null ? NOT_AVAILABLE : signedEurFormatter.format(n)
}

/** A change in percentage points: `"1.25"` → `"+1.25%"`; missing values → `"—"`. */
export function formatSignedPercent(value: Numeric): string {
  const n = toNumber(value)
  return n === null ? NOT_AVAILABLE : signedPercentFormatter.format(n / 100)
}

/** A number of shares, up to 10 decimals: `"2.500000"` → `"2.5"`, `"1200"` → `"1,200"`. */
export function formatShares(value: Numeric): string {
  const n = toNumber(value)
  return n === null ? NOT_AVAILABLE : sharesFormatter.format(n)
}

/** An ISO date-time, in the user's time zone: `"15 Mar 2027, 10:30"`; missing → `"—"`. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return NOT_AVAILABLE
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? NOT_AVAILABLE : dateTimeFormatter.format(date)
}

/** `-1` for losses, `1` for gains, `0` for no change or missing values. */
export function changeSign(value: Numeric): -1 | 0 | 1 {
  const n = toNumber(value)
  if (n === null || n === 0) return 0
  return n > 0 ? 1 : -1
}
