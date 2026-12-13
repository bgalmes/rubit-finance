<script setup lang="ts">
import type { HistoryRange } from '~/types/api'

const { t } = useI18n()
const route = useRoute()
const api = useInvestmentsApi()

const symbol = String((route.params as { symbol: string }).symbol)

// The portfolio gives the headline figures (the weight needs the total).
const { data, status, error, refresh } = await useAsyncData(`asset-${symbol}`, async () => {
  const [portfolio, orders] = await Promise.all([api.portfolio(), api.orders(symbol)])
  return { portfolio, orders }
})

// The charts load on their own: Yahoo can be slow, or down, without hiding the rest.
const range = ref<HistoryRange>('max')
const history = useLazyAsyncData(
  `asset-history-${symbol}`,
  () => api.history(symbol, range.value),
  { watch: [range] },
)

const years = ref(10)
const monthly = ref<number | null>(null)
// What the scenarios are asked for, once the typing stops.
const contribution = ref(0)
let typing: ReturnType<typeof setTimeout> | undefined
watch(monthly, (amount) => {
  clearTimeout(typing)
  typing = setTimeout(() => (contribution.value = amount ?? 0), 400)
})
onUnmounted(() => clearTimeout(typing))
const projection = useLazyAsyncData(
  `asset-projection-${symbol}`,
  () => api.projection(symbol, years.value, contribution.value),
  { watch: [years, contribution] },
)

async function reload() {
  void history.refresh()
  void projection.refresh()
  await refresh()
}

const { modalOpen, editing, actionError, openEdit, save, remove } = useOrderActions(reload)

const orders = computed(() => data.value?.orders ?? [])
/** Missing when the asset is sold out. */
const holding = computed(() => data.value?.portfolio.holdings.find(h => h.symbol === symbol))
const asset = computed(() => holding.value ?? orders.value[0])
const exchange = computed(() => holding.value?.exchange)

const signClass = (value: string | null) =>
  ({ '-1': 'text-error', '0': 'text-muted', '1': 'text-success' })[changeSign(value)]

const figures = computed(() => {
  const row = holding.value
  if (!row) return []
  return [
    { key: 'value', label: t('investments.columns.value'), text: formatEUR(row.value_eur) },
    {
      key: 'change',
      label: t('investments.columns.change'),
      text: formatSignedEUR(row.change_eur),
      detail: formatSignedPercent(row.change_pct),
      class: signClass(row.change_eur),
    },
    { key: 'invested', label: t('investments.invested'), text: formatEUR(row.invested_eur) },
    {
      key: 'pnl',
      label: t('investments.pnl'),
      text: formatSignedEUR(row.pnl_eur),
      detail: formatSignedPercent(row.pnl_pct),
      class: signClass(row.pnl_eur),
    },
    { key: 'shares', label: t('investments.columns.shares'), text: formatShares(row.shares) },
    { key: 'price', label: t('investments.columns.price'), text: formatMoney(row.price, row.currency) },
    { key: 'avgPrice', label: t('investments.columns.avgPrice'), text: formatMoney(row.avg_price, row.currency) },
    { key: 'weight', label: t('investments.columns.weight'), text: formatPercent(row.weight_pct) },
  ]
})
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center gap-2">
      <UButton
        icon="i-lucide-arrow-left"
        color="neutral"
        variant="ghost"
        :aria-label="t('common.back')"
        to="/investments"
      />
      <div>
        <h1 class="text-2xl font-semibold" data-testid="name">
          {{ asset?.name ?? symbol }}
        </h1>
        <div class="flex flex-wrap items-center gap-2 text-sm text-muted">
          <span data-testid="symbol">{{ symbol }}<template v-if="exchange"> · {{ exchange }}</template></span>
          <UBadge
            v-if="asset"
            :label="t(`investments.type.${asset.type}`)"
            color="neutral"
            variant="subtle"
            size="sm"
          />
          <UBadge
            v-if="holding?.stale"
            :label="t('investments.staleBadge')"
            color="warning"
            variant="subtle"
            size="sm"
          />
          <UBadge
            v-if="holding?.unlisted"
            :label="t('investments.unlisted')"
            color="warning"
            variant="subtle"
            size="sm"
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
    <UAlert
      v-if="actionError"
      color="error"
      variant="subtle"
      :title="actionError"
      :close="true"
      @update:open="actionError = null"
    />

    <template v-if="data">
      <div v-if="holding" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <UCard v-for="figure in figures" :key="figure.key">
          <div class="text-sm text-muted">
            {{ figure.label }}
          </div>
          <div class="text-2xl font-semibold tabular-nums" :class="figure.class" :data-testid="figure.key">
            {{ figure.text }}
            <span v-if="figure.detail" class="text-base">({{ figure.detail }})</span>
          </div>
        </UCard>
      </div>
      <UAlert
        v-else
        color="neutral"
        variant="subtle"
        :title="t('investments.asset.notHeld')"
      />

      <template v-if="orders.length">
        <AssetValueChart
          v-model:range="range"
          :history="history.data.value"
          :error="history.error.value"
          :loading="history.status.value === 'pending'"
        />
        <AssetProjectionChart
          v-model:years="years"
          v-model:monthly="monthly"
          :projection="projection.data.value"
          :error="projection.error.value"
          :loading="projection.status.value === 'pending'"
        />
      </template>

      <h2 class="text-lg font-semibold">
        {{ t('investments.orders.title') }}
      </h2>
      <OrdersTable
        :orders="orders"
        :loading="status === 'pending'"
        @edit="openEdit"
        @remove="remove"
      />
    </template>

    <OrderModal
      v-model:open="modalOpen"
      :order="editing"
      :side="editing?.side ?? 'buy'"
      :holdings="[]"
      :search="api.search"
      :quote="api.quote"
      :fx-rate="api.fxRate"
      :save="save"
    />
  </div>
</template>
