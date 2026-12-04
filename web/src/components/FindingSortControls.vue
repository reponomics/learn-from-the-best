<script setup lang="ts">
import type { SortDirection } from '../useTableSort'

defineProps<{ sort: string; direction: SortDirection; options: { value: string; label: string }[] }>()
const emit = defineEmits<{ select: [string] }>()
</script>

<template>
  <div class="finding-sort-controls">
    <label>Sort by<select data-testid="chart-sort" :value="sort" @change="emit('select', ($event.target as HTMLSelectElement).value)"><option v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</option></select></label>
    <button type="button" class="reverse-sort" data-testid="chart-sort-direction" :aria-label="direction === 'descending' ? 'Sort lowest to highest' : 'Sort highest to lowest'" @click="emit('select', sort)"><span aria-hidden="true">{{ direction === 'descending' ? '↓' : '↑' }}</span> {{ direction === 'descending' ? 'Highest first' : 'Lowest first' }}</button>
  </div>
</template>

<style scoped>
.finding-sort-controls { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-2) var(--space-3); margin: var(--space-3) 0; font: var(--type-caption); }
label { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); min-width: 0; }
select, button { font: inherit; padding: var(--space-1) var(--space-2); }
select { max-width: 100%; min-width: 0; }
button { white-space: nowrap; }
</style>
