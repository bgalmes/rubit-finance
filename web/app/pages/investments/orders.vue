<script setup lang="ts">
import type { Order } from '~/types/api'
import { orderFormToUpdate, type OrderFormState } from '~/utils/order-form'

const ALL = '__all__'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const api = useInvestmentsApi()
const { data: orders, status, error, refresh } = await useAsyncData('orders', () => api.orders())

// The asset filter lives in the URL (`?symbol=`), so a holding can link to its orders.
const filter = computed({
  get: () => (typeof route.query.symbol === 'string' && route.query.symbol) || ALL,
  set: (value: string) => {
    void router.replace({ query: value === ALL ? {} : { symbol: value } })
  },
})

const assetItems = computed(() => {
  const assets = new Map<string, string>()
  for (const order of orders.value ?? []) assets.set(order.symbol, order.name)
  return [
    { label: t('investments.orders.allAssets'), value: ALL },
    ...[...assets].map(([symbol, name]) => ({ label: `${name} (${symbol})`, value: symbol }))
      .sort((a, b) => a.label.localeCompare(b.label)),
  ]
})

const shown = computed(() =>
  (orders.value ?? []).filter(order => filter.value === ALL || order.symbol === filter.value),
)

const modalOpen = ref(false)
const editing = ref<Order | null>(null)
const actionError = ref<string | null>(null)

function openEdit(order: Order) {
  editing.value = order
  modalOpen.value = true
}

async function save(state: OrderFormState) {
  if (!editing.value) return
  await api.updateOrder(editing.value.id, orderFormToUpdate(state))
  await refresh()
}

async function remove(order: Order) {
  const message = t(`investments.orders.deleteConfirm.${order.side}`, {
    shares: formatShares(order.shares),
    name: order.name,
    date: formatDate(order.date),
  })
  if (!window.confirm(message)) return
  actionError.value = null
  try {
    await api.removeOrder(order.id)
    await refresh()
  }
  catch (err) {
    actionError.value = apiErrorStatus(err) === 409
      ? apiErrorMessage(err)
      : t('common.error', { message: apiErrorMessage(err) })
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <UButton
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          :aria-label="t('common.back')"
          to="/investments"
        />
        <h1 class="text-2xl font-semibold">
          {{ t('investments.orders.title') }}
        </h1>
      </div>
      <div class="flex flex-wrap gap-2">
        <USelect
          v-model="filter"
          :items="assetItems"
          :aria-label="t('investments.orders.filter')"
          class="min-w-56"
        />
        <UButton
          icon="i-lucide-upload"
          color="neutral"
          variant="outline"
          :label="t('investments.import.button')"
          to="/investments/import"
        />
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

    <OrdersTable
      :orders="shown"
      :loading="status === 'pending'"
      @edit="openEdit"
      @remove="remove"
    />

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
