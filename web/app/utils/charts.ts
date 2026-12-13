// Data and labels for the charts. Like format.ts, it's for display only: all maths happens
// in the API.
import type { ProjectionPoint, ValuePoint } from '../types/api'

export interface ValueRow {
  date: string
  time: number
  value: number
  invested: number
}

export interface ProjectionRow {
  date: string
  time: number
  p10: number
  p50: number
  p90: number
  contributed: number
}

/** An ISO `YYYY-MM-DD` day as a timestamp, at midnight UTC. */
export const dayTime = (date: string): number => Date.parse(`${date}T00:00:00Z`)

export function valueRows(points: ValuePoint[]): ValueRow[] {
  return points.map(point => ({
    date: point.date,
    time: dayTime(point.date),
    value: Number(point.value_eur),
    invested: Number(point.invested_eur),
  }))
}

export function projectionRows(points: ProjectionPoint[]): ProjectionRow[] {
  return points.map(point => ({
    date: point.date,
    time: dayTime(point.date),
    p10: Number(point.p10),
    p50: Number(point.p50),
    p90: Number(point.p90),
    contributed: Number(point.contributed),
  }))
}

/** The last point of each month, newest first: the value chart's table. */
export function monthEnds(rows: ValueRow[]): ValueRow[] {
  const months = new Map(rows.map(row => [row.date.slice(0, 7), row]))
  return [...months.values()].reverse()
}

/** Today and the end of each year of a monthly projection: the scenarios' table. */
export function yearEnds(rows: ProjectionRow[]): ProjectionRow[] {
  return rows.filter((_, month) => month % 12 === 0)
}

const compactEur = new Intl.NumberFormat('en', {
  style: 'currency',
  currency: 'EUR',
  notation: 'compact',
  maximumFractionDigits: 1,
})
const plainEur = new Intl.NumberFormat('en', {
  style: 'currency',
  currency: 'EUR',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
})

/** A tick of a euro axis: `"€1,500"`, `"€12K"`. */
export function axisEUR(value: number): string {
  return (Math.abs(value) >= 10000 ? compactEur : plainEur).format(value)
}

const tickDay = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const tickMonth = new Intl.DateTimeFormat('en', { month: 'short', year: 'numeric', timeZone: 'UTC' })
const tickYear = new Intl.DateTimeFormat('en', { year: 'numeric', timeZone: 'UTC' })

/** A tick of a time axis, as detailed as the span between `first` and `last` needs. */
export function axisDate(time: number, first: number, last: number): string {
  const days = (last - first) / 86_400_000
  const formatter = days <= 92 ? tickDay : days <= 1100 ? tickMonth : tickYear
  return formatter.format(time)
}

export interface TooltipRow {
  label: string
  value: string
  color: string
}

/** A chart tooltip: values lead, each keyed by a stroke of its series' colour. */
export function chartTooltip(title: string, rows: TooltipRow[]): HTMLElement {
  const element = (tag: string, className: string, text = '') => {
    const node = document.createElement(tag)
    node.className = className
    node.textContent = text
    return node
  }
  const tooltip = element('div', 'space-y-1 text-xs')
  tooltip.append(element('div', 'text-muted', title))
  for (const row of rows) {
    const line = element('div', 'flex items-center gap-2 whitespace-nowrap')
    const key = element('span', 'inline-block h-0.5 w-3')
    key.style.backgroundColor = row.color
    line.append(key, element('span', 'font-semibold tabular-nums', row.value), element('span', 'text-muted', row.label))
    tooltip.append(line)
  }
  return tooltip
}
