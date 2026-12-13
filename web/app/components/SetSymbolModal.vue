<script setup lang="ts">
import type { AssetMatch, Holding } from '~/types/api'

const props = defineProps<{
  /** The asset without market data. */
  holding: Holding | null
  search: (query: string) => Promise<AssetMatch[]>
  save: (symbol: string) => Promise<unknown>
}>()
const open = defineModel<boolean>('open', { required: true })
const { t } = useI18n()

const symbol = ref<string | undefined>()
const saving = ref(false)
const errorMessage = ref<string | null>(null)

watch(open, (isOpen) => {
  if (!isOpen) return
  symbol.value = undefined
  errorMessage.value = null
})

function report(error: unknown) {
  if (error === null) {
    errorMessage.value = null
    return
  }
  const [field] = apiFieldErrors(error)
  errorMessage.value = field?.message ?? apiErrorMessage(error)
}

async function submit() {
  if (!symbol.value) return
  errorMessage.value = null
  saving.value = true
  try {
    await props.save(symbol.value)
    open.value = false
  }
  catch (error) {
    report(error)
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    :title="t('investments.setSymbol.title', { name: holding?.name ?? '' })"
    :description="t('investments.setSymbol.description')"
  >
    <template #body>
      <div class="space-y-5">
        <UFormField :label="t('investments.setSymbol.symbol')" :help="symbol">
          <AssetSearch v-model="symbol" :search="search" @error="report" />
        </UFormField>
        <UAlert v-if="errorMessage" color="error" variant="subtle" :title="errorMessage" />
        <div class="flex gap-2">
          <UButton :label="t('common.save')" :loading="saving" :disabled="!symbol" @click="submit" />
          <UButton color="neutral" variant="ghost" :label="t('common.cancel')" @click="open = false" />
        </div>
      </div>
    </template>
  </UModal>
</template>
