<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { AssetMatch, ImportPreview, ImportProduct } from '~/types/api'
import { effectiveAction, hasWork, manualOrders, type ImportChoices } from '~/utils/import-form'

const props = defineProps<{
  preview: ImportPreview
  search: (query: string) => Promise<AssetMatch[]>
}>()
const emit = defineEmits<{ error: [error: unknown] }>()
const choices = defineModel<ImportChoices>('choices', { required: true })
const { t } = useI18n()

const columns = computed<TableColumn<ImportProduct>[]>(() => [
  { id: 'product', header: t('investments.import.columns.product') },
  { id: 'orders', header: t('investments.import.columns.orders') },
  { id: 'listing', header: t('investments.import.columns.listing') },
  { id: 'action', header: t('investments.import.columns.action') },
])

const choiceOf = (product: ImportProduct) => choices.value[product.key]!
const manual = (product: ImportProduct) => manualOrders(props.preview, choiceOf(product))

function update(product: ImportProduct, changes: Partial<ImportChoices[string]>) {
  choices.value = { ...choices.value, [product.key]: { ...choiceOf(product), ...changes } }
}

function actionItems(product: ImportProduct) {
  const action = (value: 'import' | 'replace' | 'skip', label = value as string) =>
    ({ value, label: t(`investments.import.action.${label}`) })
  return manual(product) > 0
    ? [action('import', 'keep'), action('replace'), action('skip')]
    : [action('import'), action('skip')]
}

/** Which listing is picked: `"NVD.DE · XETRA · €170.00"`. */
function listingDetails(product: ImportProduct): string {
  const { symbol } = choiceOf(product)
  if (!symbol) return ''
  const found = product.candidates.find(c => c.symbol === symbol)
  if (!found) return symbol
  return [symbol, found.exchange, formatMoney(found.price, found.currency)].filter(Boolean).join(' · ')
}

// The price was checked for the proposed listing only.
const mismatch = (product: ImportProduct) =>
  product.price_mismatch && choiceOf(product).symbol === product.symbol
</script>

<template>
  <UTable :data="preview.products" :columns="columns" class="rounded-md border border-default">
    <template #product-cell="{ row }">
      <div class="font-medium" data-cell="name">
        {{ row.original.name }}
      </div>
      <div class="text-xs text-muted">
        {{ row.original.key }} · {{ t(`investments.type.${row.original.type}`) }}
      </div>
    </template>
    <template #orders-cell="{ row }">
      <div class="text-sm" data-cell="orders">
        <div v-if="row.original.new_orders">
          {{ t('investments.import.newOrders', row.original.new_orders) }}
        </div>
        <div v-if="row.original.imported_orders" class="text-muted">
          {{ t('investments.import.importedOrders', row.original.imported_orders) }}
        </div>
      </div>
    </template>
    <template #listing-cell="{ row }">
      <div class="w-80 space-y-1 whitespace-normal">
        <div v-if="row.original.asset_symbol" class="text-sm font-medium" data-cell="asset">
          {{ row.original.asset_symbol }}
        </div>
        <AssetSearch
          v-else
          :model-value="choiceOf(row.original).symbol"
          :search="search"
          :suggestions="row.original.candidates"
          :none-label="t('investments.import.noListing')"
          :aria-label="`${t('investments.import.columns.listing')}: ${row.original.name}`"
          @update:model-value="(symbol: string | undefined) => update(row.original, { symbol })"
          @error="error => emit('error', error)"
        />
        <p v-if="!row.original.asset_symbol && listingDetails(row.original)" class="text-xs text-muted" data-cell="listing">
          {{ listingDetails(row.original) }}
        </p>
        <p v-if="mismatch(row.original)" class="text-xs text-warning" data-cell="mismatch">
          {{ t('investments.import.priceMismatch', { pct: formatSignedPercent(row.original.price_diff_pct) }) }}
        </p>
        <p v-if="row.original.estimated_orders" class="text-xs text-muted">
          {{ t('investments.import.estimated', row.original.estimated_orders) }}
        </p>
        <p v-if="manual(row.original)" class="text-xs text-warning" data-cell="manual">
          {{ t('investments.import.manual', manual(row.original)) }}
        </p>
        <p v-if="row.original.oversold" class="text-xs text-error" data-cell="oversold">
          {{ row.original.oversold }}
        </p>
      </div>
    </template>
    <template #action-cell="{ row }">
      <USelect
        v-if="hasWork(row.original, manual(row.original))"
        :model-value="effectiveAction(choiceOf(row.original), manual(row.original))"
        :items="actionItems(row.original)"
        :aria-label="t('investments.import.actionFor', { name: row.original.name })"
        class="w-36"
        @update:model-value="action => update(row.original, { action })"
      />
      <span v-else class="text-muted">{{ NOT_AVAILABLE }}</span>
    </template>
  </UTable>
</template>
