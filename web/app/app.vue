<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'

const { t } = useI18n()
const route = useRoute()

const inMortgages = computed(
  () => route.path === '/' || route.path.startsWith('/mortgages') || route.path === '/compare',
)

// One entry per module; a module's pages are listed under it.
const nav = computed<NavigationMenuItem[]>(() => [
  {
    label: t('app.nav.mortgages'),
    icon: 'i-lucide-house',
    active: inMortgages.value,
    children: [
      { label: t('app.nav.mortgageList'), to: '/', icon: 'i-lucide-list' },
      { label: t('app.nav.new'), to: '/mortgages/new', icon: 'i-lucide-plus' },
      { label: t('app.nav.compare'), to: '/compare', icon: 'i-lucide-columns-3' },
    ],
  },
  {
    label: t('app.nav.investments'),
    icon: 'i-lucide-chart-line',
    active: route.path.startsWith('/investments'),
    children: [
      { label: t('app.nav.portfolio'), to: '/investments', icon: 'i-lucide-wallet' },
      { label: t('app.nav.orders'), to: '/investments/orders', icon: 'i-lucide-list' },
    ],
  },
])
</script>

<template>
  <UApp>
    <NuxtRouteAnnouncer />
    <header class="border-b border-default">
      <UContainer class="flex h-14 items-center justify-between gap-4">
        <NuxtLink to="/" class="font-semibold">
          {{ t('app.title') }}
        </NuxtLink>
        <UNavigationMenu :items="nav" content-orientation="vertical" />
      </UContainer>
    </header>
    <UContainer class="py-8">
      <NuxtPage />
    </UContainer>
  </UApp>
</template>
