<script setup lang="ts">
import { CurveType, Scale } from '@unovis/ts'
import { VisArea, VisAxis, VisCrosshair, VisLine, VisTooltip, VisXYContainer } from '@unovis/vue'
import type { Projection } from '~/types/api'
import type { ProjectionRow } from '~/utils/charts'

const props = defineProps<{
  projection?: Projection | null
  error?: unknown
  loading?: boolean
}>()
const years = defineModel<number>('years', { required: true })
/** `null` or `undefined` while the field is empty. */
const monthly = defineModel<number | null>('monthly', { default: null })
const { t } = useI18n()

const HORIZONS = [1, 5, 10, 20]
const MAX_MONTHLY = 1_000_000

/** Whole euros within what the API takes; `null` for an empty field. */
function setMonthly(text: string | number | null | undefined) {
  const empty = text === '' || text === null || text === undefined
  monthly.value = empty ? null : Math.min(Math.max(Math.round(Number(text)) || 0, 0), MAX_MONTHLY)
}

// Listed from the top line to the bottom one.
const SERIES = [
  { key: 'p90', color: 'var(--series-3)' },
  { key: 'p50', color: 'var(--series-1)' },
  { key: 'p10', color: 'var(--series-2)' },
  { key: 'contributed', color: 'var(--series-reference)' },
] as const

const rows = computed(() => projectionRows(props.projection?.points ?? []))
const table = computed(() => yearEnds(rows.value))
const series = computed(() => SERIES.map(item => ({
  ...item,
  label: t(`investments.asset.projection.series.${item.key}`),
  dashed: item.key === 'contributed',
  y: (row: ProjectionRow) => row[item.key],
})))

// Days are UTC midnights: in local time the ticks could fall in the month before.
const xScale = Scale.scaleUtc()
const x = (row: ProjectionRow) => row.time
// The band runs from p10 to p90: its height, stacked on p10.
const bandHeight = (row: ProjectionRow) => row.p90 - row.p10
const bandBase = (row: ProjectionRow) => row.p10
const circleColor = (_: unknown, index: number) => SERIES[index]!.color
const xTick = (time: number | Date) =>
  axisDate(Number(time), rows.value[0]?.time ?? 0, rows.value.at(-1)?.time ?? 0)
const yTick = (amount: number | Date) => axisEUR(Number(amount))

function tooltip(row: ProjectionRow): HTMLElement {
  return chartTooltip(formatMonth(row.date), series.value.map(item => ({
    label: item.label,
    value: formatEUR(row[item.key]),
    color: item.color,
  })))
}
</script>

<template>
  <UCard>
    <div class="space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-lg font-semibold">
          {{ t('investments.asset.projection.title') }}
        </h2>
        <div class="flex flex-wrap items-center gap-3">
          <label class="flex items-center gap-2 text-sm text-muted">
            {{ t('investments.asset.projection.monthly') }}
            <UInput
              :model-value="String(monthly ?? '')"
              type="number"
              inputmode="numeric"
              min="0"
              :max="MAX_MONTHLY"
              step="1"
              placeholder="0"
              class="w-32"
              size="sm"
              @update:model-value="setMonthly"
            />
          </label>
          <div class="flex gap-1" role="group" :aria-label="t('investments.asset.projection.horizon')">
            <UButton
              v-for="option in HORIZONS"
              :key="option"
              :label="t('investments.asset.projection.years', option)"
              :color="option === years ? 'primary' : 'neutral'"
              :variant="option === years ? 'subtle' : 'ghost'"
              :aria-pressed="option === years"
              size="xs"
              @click="years = option"
            />
          </div>
        </div>
      </div>

      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        :title="t('common.error', { message: apiErrorMessage(error) })"
      />
      <p v-else-if="!projection" class="py-12 text-center text-sm text-muted">
        {{ t('investments.asset.loading') }}
      </p>
      <p v-else-if="projection.reason" class="py-12 text-center text-sm text-muted" data-testid="reason">
        {{ t(`investments.asset.projection.reason.${projection.reason}`) }}
      </p>
      <div v-else class="viz-root space-y-2 transition-opacity" :class="{ 'opacity-50': loading }">
        <ChartLegend :items="series" />
        <VisXYContainer :data="rows" :height="280" :x-scale="xScale">
          <VisArea :x="x" :y="bandHeight" :baseline="bandBase" color="var(--series-1)" :opacity="0.1" />
          <VisLine
            v-for="item in series"
            :key="item.key"
            :x="x"
            :y="item.y"
            :color="item.color"
            :line-width="item.dashed ? 1.5 : 2"
            :line-dash-array="item.dashed ? [6, 4] : undefined"
            :curve-type="CurveType.Linear"
          />
          <VisAxis type="x" :tick-format="xTick" :grid-line="false" :num-ticks="5" />
          <VisAxis type="y" :tick-format="yTick" :domain-line="false" :num-ticks="5" />
          <VisCrosshair :x="x" :y="series.map(item => item.y)" :color="circleColor" :template="tooltip" />
          <VisTooltip />
        </VisXYContainer>
        <div class="space-y-1 text-xs text-muted" data-testid="caption">
          <p>
            {{ t('investments.asset.projection.basis', {
              return: formatSignedPercent(projection.annual_return_pct),
              volatility: formatPercent(projection.volatility_pct),
              date: formatDate(projection.history_from),
            }) }}
          </p>
          <p v-if="projection.capped">
            {{ t('investments.asset.projection.capped', {
              measured: formatSignedPercent(projection.measured_return_pct),
            }) }}
          </p>
          <p>{{ t('investments.asset.projection.disclaimer') }}</p>
        </div>
        <details class="text-sm">
          <summary class="cursor-pointer text-muted">
            {{ t('investments.asset.table') }}
          </summary>
          <div class="mt-2 max-h-64 overflow-auto">
            <table class="w-full tabular-nums">
              <thead>
                <tr class="text-left text-muted">
                  <th class="font-medium">
                    {{ t('investments.asset.date') }}
                  </th>
                  <th v-for="item in series" :key="item.key" class="text-right font-medium">
                    {{ item.label }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in table" :key="row.date">
                  <td>{{ formatMonth(row.date) }}</td>
                  <td v-for="item in series" :key="item.key" class="text-right">
                    {{ formatEUR(row[item.key]) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </div>
  </UCard>
</template>
