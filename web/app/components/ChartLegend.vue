<script setup lang="ts">
defineProps<{
  items: { label: string, color: string, dashed?: boolean }[]
}>()
</script>

<template>
  <ul class="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
    <li v-for="item in items" :key="item.label" class="flex items-center gap-2">
      <span
        class="inline-block w-4 border-t-2"
        :class="item.dashed ? 'border-dashed' : ''"
        :style="{ borderColor: item.color }"
      />
      {{ item.label }}
    </li>
  </ul>
</template>
