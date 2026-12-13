<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { Order } from '~/types/api'

defineProps<{
  /** Newest first, as the API sends them. */
  orders: Order[]
  loading?: boolean
}>()
const emit = defineEmits<{
  edit: [order: Order]
  remove: [order: Order]
}>()
const { t } = useI18n()

const right = { class: { th: 'text-right', td: 'text-right tabular-nums' } }

const columns = computed<TableColumn<Order>[]>(() => [
  {
    id: 'date',
    header: t('investments.orders.columns.date'),
    cell: ({ row }) => formatDate(row.original.date),
  },
  { id: 'side', header: t('investments.orders.columns.side') },
  { id: 'asset', header: t('investments.columns.asset') },
  {
    id: 'shares',
    header: t('investments.columns.shares'),
    cell: ({ row }) => formatShares(row.original.shares),
    meta: right,
  },
  {
    id: 'price',
    header: t('investments.columns.price'),
    cell: ({ row }) => formatMoney(row.original.price, row.original.currency),
    meta: right,
  },
  {
    id: 'fx',
    header: t('investments.orders.columns.fxRate'),
    cell: ({ row }) => (row.original.currency === 'EUR' ? NOT_AVAILABLE : formatShares(row.original.fx_rate)),
    meta: right,
  },
  {
    id: 'value',
    header: t('investments.columns.value'),
    cell: ({ row }) => formatEUR(row.original.value_eur),
    meta: right,
  },
  {
    id: 'fees',
    header: t('investments.orders.columns.fees'),
    cell: ({ row }) => {
      const total = Number(row.original.fee_eur) + Number(row.original.tax_eur)
      return total ? formatEUR(total) : NOT_AVAILABLE
    },
    meta: right,
  },
  { id: 'actions', header: '' },
])
</script>

<template>
  <UTable
    :data="orders"
    :columns="columns"
    :loading="loading"
    :empty="t('investments.orders.empty')"
    class="rounded-md border border-default"
  >
    <template #side-cell="{ row }">
      <UBadge
        :label="t(`investments.orders.side.${row.original.side}`)"
        :color="row.original.side === 'buy' ? 'success' : 'warning'"
        variant="subtle"
        data-cell="side"
      />
    </template>
    <template #asset-cell="{ row }">
      <div class="min-w-40 max-w-64 whitespace-normal font-medium" data-cell="name">
        {{ row.original.name }}
      </div>
      <div class="text-xs text-muted" data-cell="symbol">
        {{ row.original.symbol }}
      </div>
    </template>
    <template #actions-cell="{ row }">
      <div class="flex justify-end gap-1">
        <UButton
          icon="i-lucide-pencil"
          color="neutral"
          variant="ghost"
          :aria-label="t('common.edit')"
          @click="emit('edit', row.original)"
        />
        <UButton
          icon="i-lucide-trash-2"
          color="error"
          variant="ghost"
          :aria-label="t('common.delete')"
          @click="emit('remove', row.original)"
        />
      </div>
    </template>
  </UTable>
</template>
