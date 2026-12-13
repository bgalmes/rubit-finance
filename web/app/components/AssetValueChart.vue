<script setup lang="ts">
import { CurveType, Scale } from '@unovis/ts'
import { VisAxis, VisCrosshair, VisLine, VisTooltip, VisXYContainer } from '@unovis/vue'
import type { HistoryRange, ValueHistory } from '~/types/api'
import type { ValueRow } from '~/utils/charts'

const props = defineProps<{
  history?: ValueHistory | null
  error?: unknown
  loading?: boolean
}>()
const range = defineModel<HistoryRange>('range', { required: true })
const { t } = useI18n()

const RANGES: HistoryRange[] = ['1m', '6m', '1y', 'ytd', 'max']
const COLORS = ['var(--series-1)', 'var(--series-2)']

const rows = computed(() => valueRows(props.history?.points ?? []))
const table = computed(() => monthEnds(rows.value))
const legend = computed(() => [
  { label: t('investments.asset.value.value'), color: COLORS[0]! },
  { label: t('investments.asset.value.invested'), color: COLORS[1]! },
])

// Days are UTC midnights: in local time the ticks could fall in the month before.
const xScale = Scale.scaleUtc()
const x = (row: ValueRow) => row.time
const value = (row: ValueRow) => row.value
const invested = (row: ValueRow) => row.invested
const circleColor = (_: unknown, index: number) => COLORS[index]!
const xTick = (time: number | Date) =>
  axisDate(Number(time), rows.value[0]?.time ?? 0, rows.value.at(-1)?.time ?? 0)
const yTick = (amount: number | Date) => axisEUR(Number(amount))

function tooltip(row: ValueRow): HTMLElement {
  return chartTooltip(formatDate(row.date), [
    { label: legend.value[0]!.label, value: formatEUR(row.value), color: COLORS[0]! },
    { label: legend.value[1]!.label, value: formatEUR(row.invested), color: COLORS[1]! },
  ])
}
</script>

<template>
  <UCard>
    <div class="space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-lg font-semibold">
          {{ t('investments.asset.value.title') }}
        </h2>
        <div class="flex gap-1" role="group" :aria-label="t('investments.asset.value.range')">
          <UButton
            v-for="option in RANGES"
            :key="option"
            :label="t(`investments.asset.value.ranges.${option}`)"
            :color="option === range ? 'primary' : 'neutral'"
            :variant="option === range ? 'subtle' : 'ghost'"
            :aria-pressed="option === range"
            size="xs"
            @click="range = option"
          />
        </div>
      </div>

      <UAlert
        v-if="error"
        color="error"
        variant="subtle"
        :title="t('common.error', { message: apiErrorMessage(error) })"
      />
      <p v-else-if="!history" class="py-12 text-center text-sm text-muted">
        {{ t('investments.asset.loading') }}
      </p>
      <p v-else-if="rows.length < 2" class="py-12 text-center text-sm text-muted">
        {{ t('investments.asset.value.empty') }}
      </p>
      <div v-else class="viz-root space-y-2 transition-opacity" :class="{ 'opacity-50': loading }">
        <ChartLegend :items="legend" />
        <VisXYContainer :data="rows" :height="280" :x-scale="xScale">
          <VisLine :x="x" :y="value" :color="COLORS[0]" :curve-type="CurveType.Linear" />
          <VisLine :x="x" :y="invested" :color="COLORS[1]" :curve-type="CurveType.StepAfter" />
          <VisAxis type="x" :tick-format="xTick" :grid-line="false" :num-ticks="5" />
          <VisAxis type="y" :tick-format="yTick" :domain-line="false" :num-ticks="5" />
          <VisCrosshair :x="x" :y="[value, invested]" :color="circleColor" :template="tooltip" />
          <VisTooltip />
        </VisXYContainer>
        <p v-if="history.weekly" class="text-xs text-muted">
          {{ t('investments.asset.value.weekly') }}
        </p>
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
                  <th v-for="item in legend" :key="item.label" class="text-right font-medium">
                    {{ item.label }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in table" :key="row.date">
                  <td>{{ formatDate(row.date) }}</td>
                  <td class="text-right">
                    {{ formatEUR(row.value) }}
                  </td>
                  <td class="text-right">
                    {{ formatEUR(row.invested) }}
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
