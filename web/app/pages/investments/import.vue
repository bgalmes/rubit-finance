<script setup lang="ts">
import type { ImportPreview, ImportResult } from '~/types/api'
import { choicesPayload, initialChoices, ordersToImport, type ImportChoices } from '~/utils/import-form'

const { t } = useI18n()
const api = useInvestmentsApi()

const content = ref('')
const preview = ref<ImportPreview | null>(null)
const choices = ref<ImportChoices>({})
const result = ref<ImportResult | null>(null)
const analyzing = ref(false)
const importing = ref(false)
const errorMessage = ref<string | null>(null)

function report(error: unknown) {
  if (error === null) {
    errorMessage.value = null
    return
  }
  const [field] = apiFieldErrors(error)
  errorMessage.value = field?.message
    ?? (apiErrorStatus(error) === 503
      ? apiErrorMessage(error)
      : t('common.error', { message: apiErrorMessage(error) }))
}

// Only the preview of the last file picked is shown.
let latest = 0

async function pick(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  const request = ++latest
  preview.value = null
  result.value = null
  errorMessage.value = null
  analyzing.value = true
  try {
    const text = await file.text()
    const found = await api.previewImport(text)
    if (request !== latest) return
    content.value = text
    choices.value = initialChoices(found)
    preview.value = found
  }
  catch (error) {
    if (request === latest) report(error)
  }
  finally {
    if (request === latest) analyzing.value = false
  }
}

const count = computed(() => (preview.value ? ordersToImport(preview.value, choices.value) : 0))
const payload = computed(() => (preview.value ? choicesPayload(preview.value, choices.value) : []))

async function submit() {
  errorMessage.value = null
  importing.value = true
  try {
    result.value = await api.runImport(content.value, payload.value)
    preview.value = null
    content.value = ''
    clearNuxtData(['orders', 'portfolio'])
  }
  catch (error) {
    report(error)
  }
  finally {
    importing.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex items-center gap-2">
      <UButton
        icon="i-lucide-arrow-left"
        color="neutral"
        variant="ghost"
        :aria-label="t('common.back')"
        to="/investments/orders"
      />
      <h1 class="text-2xl font-semibold">
        {{ t('investments.import.title') }}
      </h1>
    </div>

    <UCard v-if="!result">
      <p class="mb-4 text-sm text-muted">
        {{ t('investments.import.intro') }}
      </p>
      <UFormField :label="t('investments.import.file')">
        <input
          type="file"
          accept=".csv,text/csv"
          class="block text-sm"
          data-testid="file"
          :disabled="importing"
          @change="pick"
        >
      </UFormField>
    </UCard>

    <UAlert v-if="errorMessage" color="error" variant="subtle" :title="errorMessage" />
    <div v-if="analyzing" class="space-y-2" role="status">
      <p class="text-sm text-muted">
        {{ t('investments.import.analyzing') }}
      </p>
      <UProgress />
    </div>

    <template v-if="preview">
      <UAlert
        v-for="warning in preview.warnings"
        :key="warning.kind"
        color="warning"
        variant="subtle"
        icon="i-lucide-circle-alert"
        :title="t(`investments.import.warnings.${warning.kind}`, { products: warning.products.join(', ') })"
      />
      <p v-if="preview.cash_rows" class="text-sm text-muted">
        {{ t('investments.import.cashRows', preview.cash_rows) }}
      </p>
      <p v-if="preview.products.length === 0">
        {{ t('investments.import.nothing') }}
      </p>
      <template v-else>
        <ImportPreviewTable
          v-model:choices="choices"
          :preview="preview"
          :search="api.search"
          @error="report"
        />
        <UButton
          icon="i-lucide-upload"
          :label="count ? t('investments.import.submit', count) : t('investments.import.apply')"
          :loading="importing"
          :disabled="payload.length === 0"
          @click="submit"
        />
      </template>
    </template>

    <UCard v-if="result">
      <div class="space-y-2" data-testid="result">
        <p class="font-medium">
          {{ t('investments.import.done.imported', result.imported_orders) }}
        </p>
        <p v-if="result.already_imported" class="text-sm text-muted">
          {{ t('investments.import.done.already', result.already_imported) }}
        </p>
        <p v-if="result.replaced_orders" class="text-sm text-muted">
          {{ t('investments.import.done.replaced', result.replaced_orders) }}
        </p>
        <div v-if="result.failures.length" class="text-sm text-error">
          <p>{{ t('investments.import.done.failures') }}</p>
          <ul class="list-disc pl-5">
            <li v-for="failure in result.failures" :key="failure.key">
              {{ failure.name }}: {{ failure.reason }}
            </li>
          </ul>
        </div>
        <div class="flex gap-2 pt-2">
          <UButton :label="t('investments.import.done.portfolio')" to="/investments" />
          <UButton
            color="neutral"
            variant="outline"
            :label="t('investments.import.done.another')"
            @click="result = null"
          />
        </div>
      </div>
    </UCard>
  </div>
</template>
