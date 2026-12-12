<script setup lang="ts">
import type { FormError, FormSubmitEvent } from '@nuxt/ui'
import type { AssetMatch, AssetType, Holding } from '~/types/api'
import {
  emptyHoldingForm,
  MAX_SHARE_DECIMALS,
  validateHoldingForm,
  type HoldingFormState,
} from '~/utils/holding-form'

const SEARCH_DEBOUNCE_MS = 300

const props = defineProps<{
  /** The holding to edit; `null` to add a new one. */
  holding: Holding | null
  /** Looks up assets to add. */
  search: (query: string) => Promise<AssetMatch[]>
  /** Persists the form. A rejected 422 is shown on the matching field. */
  save: (state: HoldingFormState) => Promise<unknown>
}>()
const open = defineModel<boolean>('open', { required: true })

const { t } = useI18n()
const form = useTemplateRef('form')
const editing = computed(() => props.holding !== null)

const state = reactive<HoldingFormState>(emptyHoldingForm())
const saving = ref(false)
const generalError = ref<string | null>(null)

// The API's message for an expected answer (already held, Yahoo unreachable) reads
// better on its own; anything else gets the generic prefix.
function errorText(error: unknown): string {
  const status = apiErrorStatus(error)
  if (status === 409 || status === 503) return apiErrorMessage(error)
  return t('common.error', { message: apiErrorMessage(error) })
}

// Asset search: debounced, and only the latest answer is used.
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

const assetItems = computed(() =>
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

function typeLabel(item: unknown): string {
  const assetType = (item as { assetType?: AssetType } | null)?.assetType
  return assetType ? t(`investments.type.${assetType}`) : ''
}

// Reset whenever the modal opens.
watch(open, (isOpen) => {
  if (!isOpen) return
  Object.assign(state, {
    symbol: props.holding?.symbol,
    shares: props.holding ? Number(props.holding.shares) : null,
  })
  searchTerm.value = ''
  matches.value = []
  picked.value = null
  generalError.value = null
}, { immediate: true })

function validate(current: HoldingFormState): FormError[] {
  return validateHoldingForm(current, editing.value).map(error => ({
    name: error.name,
    message: t(error.message),
  }))
}

async function onSubmit(event: FormSubmitEvent<HoldingFormState>) {
  generalError.value = null
  saving.value = true
  try {
    await props.save(event.data)
    open.value = false
  }
  catch (error) {
    const fieldErrors = apiFieldErrors(error).filter(e => ['symbol', 'shares'].includes(e.name))
    if (fieldErrors.length > 0) form.value?.setErrors(fieldErrors)
    else generalError.value = errorText(error)
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :title="holding ? t('investments.modal.editTitle', { name: holding.name }) : t('investments.modal.addTitle')"
    :description="holding ? t('investments.modal.editDescription') : t('investments.modal.addDescription')"
  >
    <template #body>
      <UForm
        ref="form"
        :state="state"
        :validate="validate"
        class="space-y-5"
        @submit="onSubmit"
      >
        <UFormField :label="t('investments.modal.asset')" name="symbol" :required="!holding">
          <div v-if="holding" class="text-sm">
            <span class="font-medium">{{ holding.name }}</span>
            <span class="text-muted"> · {{ holding.symbol }}</span>
          </div>
          <USelectMenu
            v-else
            v-model="state.symbol"
            v-model:search-term="searchTerm"
            :items="assetItems"
            value-key="value"
            ignore-filter
            :loading="searching"
            :placeholder="t('investments.modal.searchPlaceholder')"
            :search-input="{ placeholder: t('investments.modal.searchPlaceholder') }"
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
              {{ searchTerm.trim() ? t('investments.modal.noResults') : t('investments.modal.typeToSearch') }}
            </template>
          </USelectMenu>
        </UFormField>

        <UFormField
          :label="t('investments.modal.shares')"
          :help="t('investments.modal.sharesHelp')"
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
