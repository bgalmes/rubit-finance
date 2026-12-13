import { describe, expect, it } from 'vitest'
import { axisDate, axisEUR, dayTime, monthEnds, projectionRows, valueRows, yearEnds } from '../../app/utils/charts'

describe('chart data', () => {
  it('turns decimal strings and days into numbers', () => {
    expect(valueRows([{ date: '2026-01-02', value_eur: '10.50', invested_eur: '9' }])).toEqual([
      { date: '2026-01-02', time: Date.UTC(2026, 0, 2), value: 10.5, invested: 9 },
    ])
    expect(projectionRows([
      { date: '2026-01-02', p10: '1', p50: '2', p90: '3', contributed: '1.5' },
    ])[0]).toMatchObject({ p10: 1, p50: 2, p90: 3, contributed: 1.5 })
  })

  it('keeps the last value of each month, newest first', () => {
    const rows = valueRows(['2026-01-30', '2026-01-31', '2026-02-01'].map(date => (
      { date, value_eur: '1', invested_eur: '1' }
    )))
    expect(monthEnds(rows).map(row => row.date)).toEqual(['2026-02-01', '2026-01-31'])
  })

  it('keeps today and the end of each year of a projection', () => {
    const points = Array.from({ length: 25 }, (_, month) => (
      { date: '2026-01-02', p10: `${month}`, p50: '0', p90: '0', contributed: '0' }
    ))
    expect(yearEnds(projectionRows(points)).map(row => row.p10)).toEqual([0, 12, 24])
  })
})

describe('axis labels', () => {
  it('writes euros in full under 10,000 and compact above', () => {
    expect(axisEUR(0)).toBe('€0')
    expect(axisEUR(1500)).toBe('€1,500')
    expect(axisEUR(12500)).toBe('€12.5K')
  })

  it('details dates as much as the span needs', () => {
    const first = dayTime('2026-03-05')
    expect(axisDate(first, first, dayTime('2026-04-05'))).toBe('5 Mar')
    expect(axisDate(first, first, dayTime('2027-03-05'))).toBe('Mar 2026')
    expect(axisDate(first, first, dayTime('2036-03-05'))).toBe('2026')
  })
})
