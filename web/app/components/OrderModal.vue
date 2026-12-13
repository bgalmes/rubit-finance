<script setup lang="ts">
import type { FormError, FormSubmitEvent } from '@nuxt/ui'
import type { AssetMatch, AssetQuote, AssetType, FxRate, Holding, Order, OrderSide } from '~/types/api'
import {
  emptyOrderForm,
  MAX_PRICE_DECIMALS,
  MAX_SHARE_DECIMALS,
  orderToForm,
  previewValue,
  today,
  validateOrderForm,
  type OrderField,
  type OrderFormState,
} from '~/utils/order-form'

const SEARCH_DEBOUNCE_MS = 300
const FIELDS: OrderField[] = ['symbol', 'date', 'shares', 'price', 'fx_rate']

const props = defineProps<{
  /** The order to edit; `null` to place a new one. */
  order: Order | null
  /** The side of a new order. */
  side: OrderSide
  /** The asset of a new order, when it is already chosen (selling a holding). */
  symbol?: string | null
  /** The assets held: the ones that can be sold. */
  holdings: Holding[]
  /** Looks up assets to buy. */
  search: (query: string) => Promise<AssetMatch[]>
  /** An asset's currency and latest price. */
  quote: (symbol: string) => Promise<AssetQuote>
  /** The EUR exchange rate of a currency on a date. */
  fxRate: (currency: string, date: string) => Promise<FxRate>
  /** Persists the form. A rejected 422 is shown on the matching field. */
  save: (state: OrderFormState) => Promise<unknown>
}>()
const open = defineModel<boolean>('open', { required: true })

const { t } = useI18n()
const form = useTemplateRef('form')
const editing = computed(() => props.order !== null)
const side = computed<OrderSide>(() => props.order?.side ?? props.side)
const fixedAsset = computed(() => editing.value || Boolean(props.symbol))

const state = reactive<OrderFormState>(emptyOrderForm())
const saving = ref(false)
const generalError = ref<string | null>(null)
const maxDate = today()

// The API's message for an expected answer (Yahoo unreachable, order needed by a sell)
// reads better on its own; anything else gets the generic prefix.
function errorText(error: unknown): string {
  const status = apiErrorStatus(error)
  if (status === 409 || status === 503) return apiErrorMessage(error)
  return t('common.error', { message: apiErrorMessage(error) })
}

const held = computed(() => props.holdings.find(h => h.symbol === state.symbol) ?? null)

// Asset search (buys): debounced, and only the latest answer is used.
const searchTerm = ref('')
const searching = ref(false)
const matches = ref<AssetMatch[]>([])
let searchTimer: ReturnType<typeof setTimeout> | undefined
let searchRequest = 0

watch(searchTerm, (term) => {
  clearTimeout(searchTimer)
  const query = term.trim()
  if (!query) {
    matches.value = []
    searching.value = false
    return
  }
  searching.value = true
  searchTimer = setTimeout(async () => {
    const request = ++searchRequest
    try {
      const found = await props.search(query)
      if (request === searchRequest) {
        matches.value = found
        generalError.value = null
      }
    }
    catch (error) {
      if (request === searchRequest) {
        matches.value = []
        generalError.value = errorText(error)
      }
    }
    finally {
      if (request === searchRequest) searching.value = false
    }
  }, SEARCH_DEBOUNCE_MS)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

// The picked asset stays listed (and its label shown) while the user searches again.
const picked = ref<AssetMatch | null>(null)
watch(() => state.symbol, (symbol) => {
  picked.value = matches.value.find(match => match.symbol === symbol) ?? (symbol ? picked.value : null)
})

const searchItems = computed(() =>
  [
    ...(picked.value && !matches.value.some(m => m.symbol === picked.value?.symbol) ? [picked.value] : []),
    ...matches.value,
  ].map(match => ({
    label: match.name,
    description: [match.symbol, match.exchange].filter(Boolean).join(' · '),
    value: match.symbol,
    assetType: match.type,
  })),
)

const heldItems = computed(() =>
  props.holdings.map(holding => ({
    label: `${holding.name} (${holding.symbol})`,
    value: holding.symbol,
  })),
)

function typeLabel(item: unknown): string {
  const assetType = (item as { assetType?: AssetType } | null)?.assetType
  return assetType ? t(`investments.type.${assetType}`) : ''
}

const fixedAssetLabel = computed(() => {
  if (props.order) return { name: props.order.name, symbol: props.order.symbol }
  return { name: held.value?.name ?? props.symbol ?? '', symbol: props.symbol ?? '' }
})

// The asset's currency, and the EUR rate of the order date.
const currency = ref<string | null>(null)
const assetLoading = ref(false)
const fxLoading = ref(false)
const fxError = ref<string | null>(null)
let quoteRequest = 0
let fxRequest = 0
// Changes made while the form is being reset don't trigger look-ups.
let resetting = false

async function lookUpAsset(symbol: string | undefined) {
  const request = ++quoteRequest
  currency.value = null
  assetLoading.value = false
  if (!symbol) return
  if (held.value) {
    currency.value = held.value.currency
    if (state.price === null && held.value.price !== null) state.price = Number(held.value.price)
    return
  }
  assetLoading.value = true
  try {
    const found = await props.quote(symbol)
    if (request !== quoteRequest) return
    currency.value = found.currency
    if (state.price === null) state.price = Number(found.price)
  }
  catch {
    // The rate is then entered by hand; saving reports an asset without market data.
  }
  finally {
    if (request === quoteRequest) assetLoading.value = false
  }
}

async function lookUpFx() {
  const request = ++fxRequest
  fxError.value = null
  const code = currency.value
  if (!code || !state.date) return
  if (code === 'EUR') {
    state.fx_rate = 1
    return
  }
  fxLoading.value = true
  try {
    const found = await props.fxRate(code, state.date)
    if (request === fxRequest) state.fx_rate = Number(found.rate)
  }
  catch {
    if (request === fxRequest) fxError.value = t('investments.order.fxUnavailable')
  }
  finally {
    if (request === fxRequest) fxLoading.value = false
  }
}

watch(() => state.symbol, (symbol) => {
  if (!resetting) void lookUpAsset(symbol)
})
watch([currency, () => state.date], () => {
  if (!resetting) void lookUpFx()
})

// Reset whenever the modal opens.
watch(open, async (isOpen) => {
  if (!isOpen) return
  resetting = true
  Object.assign(state, props.order ? orderToForm(props.order) : emptyOrderForm(props.side, props.symbol ?? undefined))
  searchTerm.value = ''
  matches.value = []
  picked.value = null
  generalError.value = null
  fxError.value = null
  fxLoading.value = false
  currency.value = props.order?.currency ?? null
  await nextTick()
  resetting = false
  if (!props.order && state.symbol) void lookUpAsset(state.symbol)
}, { immediate: true })

// Shown once the asset is known, unless it is quoted in EUR (rate 1).
const showFx = computed(() =>
  Boolean(state.symbol) && !assetLoading.value && currency.value !== 'EUR',
)

const valuePreview = computed(() => previewValue(state))

const title = computed(() => {
  if (props.order) return t(`investments.order.editTitle.${props.order.side}`, { name: props.order.name })
  return t(`investments.order.newTitle.${side.value}`)
})

function validate(current: OrderFormState): FormError[] {
  return validateOrderForm(current, { editing: fixedAsset.value }).map(error => ({
    name: error.name,
    message: t(error.message),
  }))
}

async function onSubmit(event: FormSubmitEvent<OrderFormState>) {
  generalError.value = null
  saving.value = true
  try {
    await props.save(event.data)
    open.value = false
  }
  catch (error) {
    const fieldErrors = apiFieldErrors(error).filter(e => (FIELDS as string[]).includes(e.name))
    if (fieldErrors.length > 0) form.value?.setErrors(fieldErrors)
    else generalError.value = errorText(error)
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <UModal v-model:open="open" :title="title" :description="t(`investments.order.description.${side}`)">
    <template #body>
      <UForm
        ref="form"
        :state="state"
        :validate="validate"
        class="space-y-5"
        @submit="onSubmit"
      >
        <UFormField
          :label="t('investments.order.asset')"
          name="symbol"
          :required="!fixedAsset"
          :help="side === 'sell' && held ? t('investments.order.held', { shares: formatShares(held.shares) }) : undefined"
        >
          <div v-if="fixedAsset" class="text-sm" data-testid="fixed-asset">
            <span class="font-medium">{{ fixedAssetLabel.name }}</span>
            <span class="text-muted"> · {{ fixedAssetLabel.symbol }}</span>
          </div>
          <USelect
            v-else-if="side === 'sell'"
            v-model="state.symbol"
            :items="heldItems"
            :placeholder="t('investments.order.pickHeld')"
            class="w-full"
          />
          <USelectMenu
            v-else
            v-model="state.symbol"
            v-model:search-term="searchTerm"
            :items="searchItems"
            value-key="value"
            ignore-filter
            :loading="searching"
            :placeholder="t('investments.order.searchPlaceholder')"
            :search-input="{ placeholder: t('investments.order.searchPlaceholder') }"
            class="w-full"
          >
            <template #item-trailing="{ item }">
              <UBadge
                :label="typeLabel(item)"
                color="neutral"
                variant="subtle"
                size="sm"
              />
            </template>
            <template #empty>
              {{ searchTerm.trim() ? t('investments.order.noResults') : t('investments.order.typeToSearch') }}
            </template>
          </USelectMenu>
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField :label="t('investments.order.date')" name="date" required>
            <UInput v-model="state.date" type="date" :max="maxDate" class="w-full" />
          </UFormField>
          <UFormField
            :label="currency ? t('investments.order.priceIn', { currency }) : t('investments.order.price')"
            name="price"
            required
          >
            <UInputNumber
              v-model="state.price"
              :format-options="{ maximumFractionDigits: MAX_PRICE_DECIMALS }"
              locale="en"
              :min="0"
              :step="1"
              :step-snapping="false"
              class="w-full"
            />
          </UFormField>
        </div>

        <UFormField
          :label="t('investments.order.shares')"
          :help="valuePreview === null ? t('investments.order.sharesHelp') : t('investments.order.valuePreview', { value: formatEUR(valuePreview) })"
          name="shares"
          required
        >
          <UInputNumber
            v-model="state.shares"
            :format-options="{ maximumFractionDigits: MAX_SHARE_DECIMALS }"
            locale="en"
            :min="0"
            :step="1"
            :step-snapping="false"
            class="w-full"
          />
        </UFormField>
        <UFormField
          v-if="showFx"
          :label="currency ? t('investments.order.fxRate', { currency }) : t('investments.order.fxRateUnknown')"
          :help="fxError ?? (currency ? t('investments.order.fxHelp', { currency }) : t('investments.order.fxHelpUnknown'))"
          name="fx_rate"
          required
        >
          <UInputNumber
            v-model="state.fx_rate"
            :format-options="{ maximumFractionDigits: MAX_PRICE_DECIMALS }"
            locale="en"
            :min="0"
            :step="0.01"
            :step-snapping="false"
            :disabled="fxLoading"
            class="w-full"
          />
        </UFormField>

        <UAlert v-if="generalError" color="error" variant="subtle" :title="generalError" />

        <div class="flex gap-2">
          <UButton type="submit" :loading="saving" :label="t('common.save')" />
          <UButton
            color="neutral"
            variant="ghost"
            :label="t('common.cancel')"
            @click="open = false"
          />
        </div>
      </UForm>
    </template>
  </UModal>
</template>
