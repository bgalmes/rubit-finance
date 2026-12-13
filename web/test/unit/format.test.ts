import { describe, expect, it } from 'vitest'
import {
  changeSign,
  formatDate,
  formatDateTime,
  formatEUR,
  formatMoney,
  formatMonth,
  formatPercent,
  formatShares,
  formatSignedEUR,
  formatSignedPercent,
  NOT_AVAILABLE,
} from '../../app/utils/format'

describe('formatEUR', () => {
  it('formats decimal strings as euros', () => {
    expect(formatEUR('843.21')).toBe('€843.21')
    expect(formatEUR('200000.00')).toBe('€200,000.00')
    expect(formatEUR(0)).toBe('€0.00')
  })

  it('shows a dash for missing values', () => {
    expect(formatEUR(null)).toBe(NOT_AVAILABLE)
    expect(formatEUR(undefined)).toBe(NOT_AVAILABLE)
    expect(formatEUR('')).toBe(NOT_AVAILABLE)
    expect(formatEUR('abc')).toBe(NOT_AVAILABLE)
  })
})

describe('formatPercent', () => {
  it('formats percentage points', () => {
    expect(formatPercent('80.00')).toBe('80.00%')
    expect(formatPercent('3')).toBe('3.00%')
    expect(formatPercent('3.125')).toBe('3.125%')
  })

  it('shows a dash for missing values', () => {
    expect(formatPercent(null)).toBe(NOT_AVAILABLE)
  })
})

describe('formatMonth and formatDate', () => {
  it('formats ISO dates', () => {
    expect(formatMonth('2027-03-01')).toBe('Mar 2027')
    expect(formatMonth('2027-12-01')).toBe('Dec 2027')
    expect(formatDate('2027-03-15')).toBe('15 Mar 2027')
  })

  it('shows a dash for missing values', () => {
    expect(formatMonth(null)).toBe(NOT_AVAILABLE)
    expect(formatDate('')).toBe(NOT_AVAILABLE)
    expect(formatDate('nope')).toBe(NOT_AVAILABLE)
  })
})

describe('formatMoney', () => {
  it('formats amounts in their own currency', () => {
    expect(formatMoney('231.4', 'USD')).toBe('$231.40')
    expect(formatMoney('1.155', 'GBP')).toBe('£1.155')
    expect(formatMoney('44534.30078125', 'EUR')).toBe('€44,534.3008')
    expect(formatMoney('1500', 'JPY')).toBe('¥1,500')
  })

  it('falls back to the code for unknown currencies', () => {
    expect(formatMoney('12.5', 'NOTACURRENCY')).toBe('12.5 NOTACURRENCY')
  })

  it('shows a dash for missing values', () => {
    expect(formatMoney(null, 'USD')).toBe(NOT_AVAILABLE)
  })
})

describe('signed changes', () => {
  it('formats with a sign', () => {
    expect(formatSignedEUR('12.3')).toBe('+€12.30')
    expect(formatSignedEUR('-4')).toBe('-€4.00')
    expect(formatSignedEUR('0.00')).toBe('€0.00')
    expect(formatSignedPercent('1.25')).toBe('+1.25%')
    expect(formatSignedPercent('-2.5')).toBe('-2.50%')
  })

  it('shows a dash for missing values', () => {
    expect(formatSignedEUR(null)).toBe(NOT_AVAILABLE)
    expect(formatSignedPercent(null)).toBe(NOT_AVAILABLE)
  })

  it('tells the direction', () => {
    expect(changeSign('3')).toBe(1)
    expect(changeSign('-0.01')).toBe(-1)
    expect(changeSign('0.00')).toBe(0)
    expect(changeSign(null)).toBe(0)
  })
})

describe('formatShares', () => {
  it('shows up to 10 decimals', () => {
    expect(formatShares('2.500000')).toBe('2.5')
    expect(formatShares('1200')).toBe('1,200')
    expect(formatShares('0.1234567891')).toBe('0.1234567891')
    expect(formatShares('1E-7')).toBe('0.0000001')
    expect(formatShares(null)).toBe(NOT_AVAILABLE)
  })
})

describe('formatDateTime', () => {
  it('formats ISO date-times', () => {
    // Shown in the user's time zone: 10:00 local is the same text wherever the tests run.
    expect(formatDateTime(new Date(2026, 11, 12, 10, 0).toISOString())).toBe('12 Dec 2026, 10:00')
    expect(formatDateTime(null)).toBe(NOT_AVAILABLE)
    expect(formatDateTime('nope')).toBe(NOT_AVAILABLE)
  })
})
