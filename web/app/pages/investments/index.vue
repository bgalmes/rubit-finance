<script setup lang="ts">
import type { Holding } from '~/types/api'
import { holdingFormToPayload, holdingFormToUpdate, type HoldingFormState } from '~/utils/holding-form'

const { t } = useI18n()
const api = useInvestmentsApi()
const { data: portfolio, status, error, refresh } = await useAsyncData('portfolio', api.portfolio)

const modalOpen = ref(false)
const editing = ref<Holding | null>(null)

function openAdd() {
  editing.value = null
  modalOpen.value = true
}

function openEdit(holding: Holding) {
  editing.value = holding
  modalOpen.value = true
}

async function save(state: HoldingFormState) {
  if (editing.value) await api.update(editing.value.id, holdingFormToUpdate(state))
  else await api.create(holdingFormToPayload(state))
  await refresh()
}

async function remove(holding: Holding) {
  if (!window.confirm(t('investments.deleteConfirm', { name: holding.name }))) return
  await api.remove(holding.id)
  await refresh()
}

const changeClass = computed(() =>
  ({ '-1': 'text-error', '0': 'text-muted', '1': 'text-success' })[
    changeSign(portfolio.value?.change_eur)
  ],
)
const hasHoldings = computed(() => (portfolio.value?.holdings.length ?? 0) > 0)
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-semibold">
        {{ t('investments.title') }}
      </h1>
      <div class="flex gap-2">
        <UButton
          icon="i-lucide-refresh-cw"
          color="neutral"
          variant="outline"
          :label="t('common.refresh')"
          :loading="status === 'pending'"
          @click="refresh()"
        />
        <UButton icon="i-lucide-plus" :label="t('investments.add')" @click="openAdd" />
      </div>
    </div>

    <UAlert
      v-if="error"
      color="error"
      variant="subtle"
      :title="t('common.error', { message: apiErrorMessage(error) })"
    />

    <template v-if="portfolio">
      <div v-if="hasHoldings" class="grid gap-4 sm:grid-cols-2">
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
          <div class="text-3xl font-semibold tabular-nums" :class="changeClass" data-testid="change">
            {{ formatSignedEUR(portfolio.change_eur) }}
            <span class="text-lg">({{ formatSignedPercent(portfolio.change_pct) }})</span>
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
        :holdings="portfolio.holdings"
        :loading="status === 'pending'"
        @edit="openEdit"
        @remove="remove"
      />

      <p v-if="hasHoldings && !portfolio.stale && portfolio.as_of" class="text-xs text-muted">
        {{ t('investments.source', { time: formatDateTime(portfolio.as_of) }) }}
      </p>
    </template>

    <HoldingModal
      v-model:open="modalOpen"
      :holding="editing"
      :search="api.search"
      :save="save"
    />
  </div>
</template>
