<script setup lang="ts">
import type { Holding, OrderSide } from '~/types/api'
import { orderFormToPayload, type OrderFormState } from '~/utils/order-form'

const { t } = useI18n()
const api = useInvestmentsApi()
const { data: portfolio, status, error, refresh } = await useAsyncData('portfolio', api.portfolio)

const modalOpen = ref(false)
const side = ref<OrderSide>('buy')
const symbol = ref<string | null>(null)

function openOrder(newSide: OrderSide, holding: Holding | null = null) {
  side.value = newSide
  symbol.value = holding?.symbol ?? null
  modalOpen.value = true
}

async function save(state: OrderFormState) {
  await api.createOrder(orderFormToPayload(state))
  await refresh()
}

const symbolOpen = ref(false)
const unlisted = ref<Holding | null>(null)

function openSetSymbol(holding: Holding) {
  unlisted.value = holding
  symbolOpen.value = true
}

async function saveSymbol(newSymbol: string) {
  if (!unlisted.value) return
  await api.setSymbol(unlisted.value.symbol, newSymbol)
  await refresh()
}

const signClass = (value: string | null | undefined) =>
  ({ '-1': 'text-error', '0': 'text-muted', '1': 'text-success' })[changeSign(value)]
const holdings = computed(() => portfolio.value?.holdings ?? [])
const hasHoldings = computed(() => holdings.value.length > 0)
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-semibold">
        {{ t('investments.title') }}
      </h1>
      <div class="flex flex-wrap gap-2">
        <UButton
          icon="i-lucide-refresh-cw"
          color="neutral"
          variant="outline"
          :label="t('common.refresh')"
          :loading="status === 'pending'"
          @click="refresh()"
        />
        <UButton
          icon="i-lucide-list"
          color="neutral"
          variant="outline"
          :label="t('investments.orders.title')"
          to="/investments/orders"
        />
        <UButton
          icon="i-lucide-minus"
          color="neutral"
          variant="outline"
          :label="t('investments.sell')"
          :disabled="!hasHoldings"
          @click="openOrder('sell')"
        />
        <UButton icon="i-lucide-plus" :label="t('investments.buy')" @click="openOrder('buy')" />
      </div>
    </div>

    <UAlert
      v-if="error"
      color="error"
      variant="subtle"
      :title="t('common.error', { message: apiErrorMessage(error) })"
    />

    <template v-if="portfolio">
      <div v-if="hasHoldings" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <UCard>
          <div class="text-sm text-muted">
            {{ t('investments.total') }}
          </div>
          <div class="text-3xl font-semibold tabular-nums" data-testid="total">
            {{ formatEUR(portfolio.total_eur) }}
          </div>
        </UCard>
        <UCard>
          <div class="text-sm text-muted">
            {{ t('investments.dailyChange') }}
          </div>
          <div
            class="text-3xl font-semibold tabular-nums"
            :class="signClass(portfolio.change_eur)"
            data-testid="change"
          >
            {{ formatSignedEUR(portfolio.change_eur) }}
            <span class="text-lg">({{ formatSignedPercent(portfolio.change_pct) }})</span>
          </div>
        </UCard>
        <UCard>
          <div class="text-sm text-muted">
            {{ t('investments.invested') }}
          </div>
          <div class="text-3xl font-semibold tabular-nums" data-testid="invested">
            {{ formatEUR(portfolio.invested_eur) }}
          </div>
        </UCard>
        <UCard>
          <div class="text-sm text-muted">
            {{ t('investments.pnl') }}
          </div>
          <div
            class="text-3xl font-semibold tabular-nums"
            :class="signClass(portfolio.pnl_eur)"
            data-testid="pnl"
          >
            {{ formatSignedEUR(portfolio.pnl_eur) }}
            <span class="text-lg">({{ formatSignedPercent(portfolio.pnl_pct) }})</span>
          </div>
        </UCard>
      </div>

      <UAlert
        v-if="portfolio.stale"
        color="warning"
        variant="subtle"
        icon="i-lucide-wifi-off"
        :title="t('investments.stale', { time: formatDateTime(portfolio.as_of) })"
      />
      <UAlert
        v-if="portfolio.incomplete"
        color="warning"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :title="t('investments.incomplete')"
      />

      <HoldingsTable
        :holdings="holdings"
        :loading="status === 'pending'"
        @sell="holding => openOrder('sell', holding)"
        @set-symbol="openSetSymbol"
      />

      <p v-if="hasHoldings && !portfolio.stale && portfolio.as_of" class="text-xs text-muted">
        {{ t('investments.source', { time: formatDateTime(portfolio.as_of) }) }}
      </p>
    </template>

    <OrderModal
      v-model:open="modalOpen"
      :order="null"
      :side="side"
      :symbol="symbol"
      :holdings="holdings"
      :search="api.search"
      :quote="api.quote"
      :fx-rate="api.fxRate"
      :save="save"
    />
    <SetSymbolModal
      v-model:open="symbolOpen"
      :holding="unlisted"
      :search="api.search"
      :save="saveSymbol"
    />
  </div>
</template>
