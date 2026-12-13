<script setup lang="ts">
import type { TableColumn, TableRow } from '@nuxt/ui'
import type { Holding } from '~/types/api'

defineProps<{
  holdings: Holding[]
  loading?: boolean
}>()
const emit = defineEmits<{
  sell: [holding: Holding]
  setSymbol: [holding: Holding]
}>()
const { t } = useI18n()
const UButton = resolveComponent('UButton')

// Holdings without a value (no price yet) sort below everything else.
const numeric = (value: string | null) => (value === null ? -Infinity : Number(value))

const sorting = ref([{ id: 'value', desc: true }])

const detailsPath = (holding: Holding) => `/investments/assets/${encodeURIComponent(holding.symbol)}`

// UTable ignores clicks on the row's buttons and links.
function openDetails(_event: Event, row: TableRow<Holding>) {
  return navigateTo(detailsPath(row.original))
}

function sortableHeader(label: string, align: 'left' | 'right' = 'right'): TableColumn<Holding>['header'] {
  return ({ column }) => {
    const sorted = column.getIsSorted()
    return h(UButton, {
      'color': 'neutral',
      'variant': 'ghost',
      label,
      'icon': sorted
        ? sorted === 'asc'
          ? 'i-lucide-arrow-up-narrow-wide'
          : 'i-lucide-arrow-down-wide-narrow'
        : 'i-lucide-arrow-up-down',
      'trailing': align === 'right',
      'class': align === 'right' ? '-mx-2.5 ml-auto flex' : '-mx-2.5',
      'aria-label': label,
      'onClick': () => column.toggleSorting(sorted === 'asc'),
    })
  }
}

const right = { class: { th: 'text-right', td: 'text-right tabular-nums' } }

const columns = computed<TableColumn<Holding>[]>(() => [
  {
    id: 'asset',
    accessorFn: row => row.name,
    header: sortableHeader(t('investments.columns.asset'), 'left'),
  },
  {
    id: 'shares',
    accessorFn: row => Number(row.shares),
    header: sortableHeader(t('investments.columns.shares')),
    cell: ({ row }) => formatShares(row.original.shares),
    meta: right,
  },
  {
    id: 'price',
    accessorFn: row => numeric(row.price),
    header: t('investments.columns.price'),
    cell: ({ row }) => formatMoney(row.original.price, row.original.currency),
    meta: right,
  },
  {
    id: 'avgPrice',
    accessorFn: row => Number(row.avg_price),
    header: t('investments.columns.avgPrice'),
    cell: ({ row }) => formatMoney(row.original.avg_price, row.original.currency),
    meta: right,
  },
  {
    id: 'invested',
    accessorFn: row => Number(row.invested_eur),
    header: sortableHeader(t('investments.columns.invested')),
    cell: ({ row }) => formatEUR(row.original.invested_eur),
    meta: right,
  },
  {
    id: 'value',
    accessorFn: row => numeric(row.value_eur),
    header: sortableHeader(t('investments.columns.value')),
    cell: ({ row }) => formatEUR(row.original.value_eur),
    meta: right,
  },
  {
    id: 'change',
    accessorFn: row => numeric(row.change_pct),
    header: sortableHeader(t('investments.columns.change')),
    meta: right,
  },
  {
    id: 'pnl',
    accessorFn: row => numeric(row.pnl_pct),
    header: sortableHeader(t('investments.columns.pnl')),
    meta: right,
  },
  {
    id: 'weight',
    accessorFn: row => numeric(row.weight_pct),
    header: sortableHeader(t('investments.columns.weight')),
    cell: ({ row }) => formatPercent(row.original.weight_pct),
    meta: right,
  },
  { id: 'actions', header: '' },
])

const signClass = (value: string | null) =>
  ({ '-1': 'text-error', '0': 'text-muted', '1': 'text-success' })[changeSign(value)]
</script>

<template>
  <UTable
    v-model:sorting="sorting"
    :data="holdings"
    :columns="columns"
    :loading="loading"
    :empty="t('investments.empty')"
    :ui="{ th: 'px-2', td: 'px-2' }"
    class="rounded-md border border-default"
    @select="openDetails"
  >
    <template #asset-cell="{ row }">
      <!-- Long fund names wrap, so that the figures stay in view. -->
      <div class="min-w-36 max-w-60 whitespace-normal">
        <div class="font-medium" data-cell="name">
          <NuxtLink :to="detailsPath(row.original)" class="hover:underline">
            {{ row.original.name }}
          </NuxtLink>
        </div>
        <div class="text-xs text-muted" data-cell="symbol">
          {{ row.original.symbol }}<template v-if="row.original.exchange"> · {{ row.original.exchange }}</template>
        </div>
        <div class="mt-1 flex flex-wrap gap-1">
          <UBadge :label="t(`investments.type.${row.original.type}`)" color="neutral" variant="subtle" size="sm" />
          <UBadge
            v-if="row.original.stale"
            :label="t('investments.staleBadge')"
            color="warning"
            variant="subtle"
            size="sm"
          />
          <UBadge
            v-if="row.original.unlisted"
            :label="t('investments.unlisted')"
            color="warning"
            variant="subtle"
            size="sm"
          />
          <UButton
            v-if="row.original.unlisted"
            color="warning"
            variant="outline"
            size="xs"
            :label="t('investments.setSymbol.button')"
            @click="emit('setSymbol', row.original)"
          />
        </div>
      </div>
    </template>
    <template #change-cell="{ row }">
      <div :class="signClass(row.original.change_eur)" data-cell="change">
        <div>{{ formatSignedEUR(row.original.change_eur) }}</div>
        <div class="text-xs">
          {{ formatSignedPercent(row.original.change_pct) }}
        </div>
      </div>
    </template>
    <template #pnl-cell="{ row }">
      <div :class="signClass(row.original.pnl_eur)" data-cell="pnl">
        <div>{{ formatSignedEUR(row.original.pnl_eur) }}</div>
        <div class="text-xs">
          {{ formatSignedPercent(row.original.pnl_pct) }}
        </div>
      </div>
    </template>
    <template #actions-cell="{ row }">
      <div class="flex justify-end gap-1">
        <UButton
          color="neutral"
          variant="outline"
          size="xs"
          :label="t('investments.sell')"
          @click="emit('sell', row.original)"
        />
        <UButton
          icon="i-lucide-list"
          color="neutral"
          variant="ghost"
          size="xs"
          :aria-label="t('investments.orders.forAsset', { name: row.original.name })"
          :to="{ path: '/investments/orders', query: { symbol: row.original.symbol } }"
        />
      </div>
    </template>
  </UTable>
</template>
