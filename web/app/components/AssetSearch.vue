<script setup lang="ts">
import type { AssetMatch, AssetType } from '~/types/api'

const SEARCH_DEBOUNCE_MS = 300
/** The item standing for "no listing". */
const NONE = '__none__'

const props = defineProps<{
  /** Looks up assets. */
  search: (query: string) => Promise<AssetMatch[]>
  /** Offered before anything is typed. */
  suggestions?: AssetMatch[]
  /** When set, "no listing" can be picked: the model is then `undefined`. */
  noneLabel?: string
}>()
const emit = defineEmits<{
  /** A failed search, or `null` once one works again. */
  error: [error: unknown]
}>()
const model = defineModel<string | undefined>({ default: undefined })
const { t } = useI18n()

// Debounced, and only the latest answer is used.
const searchTerm = ref('')
const searching = ref(false)
const matches = ref<AssetMatch[]>([])
let timer: ReturnType<typeof setTimeout> | undefined
let latest = 0

watch(searchTerm, (term) => {
  clearTimeout(timer)
  const query = term.trim()
  if (!query) {
    matches.value = []
    searching.value = false
    return
  }
  searching.value = true
  timer = setTimeout(async () => {
    const request = ++latest
    try {
      const found = await props.search(query)
      if (request === latest) {
        matches.value = found
        emit('error', null)
      }
    }
    catch (error) {
      if (request === latest) {
        matches.value = []
        emit('error', error)
      }
    }
    finally {
      if (request === latest) searching.value = false
    }
  }, SEARCH_DEBOUNCE_MS)
})
onBeforeUnmount(() => clearTimeout(timer))

const listed = computed(() => (searchTerm.value.trim() ? matches.value : props.suggestions ?? []))

// The picked asset stays listed (and its label shown) while the user searches again.
const picked = ref<AssetMatch | null>(null)
watch(model, (symbol) => {
  picked.value = [...matches.value, ...props.suggestions ?? []].find(m => m.symbol === symbol)
    ?? (symbol ? picked.value : null)
}, { immediate: true })

const items = computed(() => {
  const kept = picked.value && !listed.value.some(m => m.symbol === picked.value?.symbol)
    ? [picked.value]
    : []
  const found = [...kept, ...listed.value].map(match => ({
    label: match.name,
    description: [match.symbol, match.exchange].filter(Boolean).join(' · '),
    value: match.symbol,
    assetType: match.type as AssetType | undefined,
  }))
  if (!props.noneLabel) return found
  return [...found, { label: props.noneLabel, description: '', value: NONE, assetType: undefined }]
})

const selected = computed({
  get: () => model.value ?? (props.noneLabel ? NONE : undefined),
  set: (value: string | undefined) => {
    model.value = value === NONE ? undefined : value
  },
})

function typeLabel(item: unknown): string {
  const assetType = (item as { assetType?: AssetType } | null)?.assetType
  return assetType ? t(`investments.type.${assetType}`) : ''
}
</script>

<template>
  <USelectMenu
    v-model="selected"
    v-model:search-term="searchTerm"
    :items="items"
    value-key="value"
    ignore-filter
    :loading="searching"
    :placeholder="t('investments.search.placeholder')"
    :search-input="{ placeholder: t('investments.search.placeholder') }"
    class="w-full"
  >
    <template #item-trailing="{ item }">
      <UBadge
        v-if="typeLabel(item)"
        :label="typeLabel(item)"
        color="neutral"
        variant="subtle"
        size="sm"
      />
    </template>
    <template #empty>
      {{ searchTerm.trim() ? t('investments.search.noResults') : t('investments.search.typeToSearch') }}
    </template>
  </USelectMenu>
</template>
