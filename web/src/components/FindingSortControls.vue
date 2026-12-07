<script setup lang="ts">
import { useId } from 'vue'
import { ElButton } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import type { SortDirection } from '../useTableSort'

defineProps<{ sort: string; direction: SortDirection; options: { value: string; label: string }[] }>()
const emit = defineEmits<{ select: [string] }>()
const selectId = `chart-sort-${useId()}`
</script>

<template>
  <div class="finding-sort-controls">
    <label :for="selectId">Sort by</label>
    <FindingSelect :id="selectId" data-testid="chart-sort" label="Sort by" :model-value="sort" :options="options" @update:model-value="emit('select', $event)" />
    <ElButton class="reverse-sort" data-testid="chart-sort-direction" :aria-label="direction === 'descending' ? 'Sort lowest to highest' : 'Sort highest to lowest'" @click="emit('select', sort)"><span aria-hidden="true">{{ direction === 'descending' ? '↓' : '↑' }}</span> {{ direction === 'descending' ? 'Highest first' : 'Lowest first' }}</ElButton>
  </div>
</template>

<style scoped>
.finding-sort-controls { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); margin: var(--space-3) 0; }
label { font: 600 .875rem/1.4 var(--font-control); color: var(--rr-muted); }
.finding-select { width: min(100%, 15rem); }
.reverse-sort { height: 36px; white-space: nowrap; }
.reverse-sort span { margin-right: var(--space-2); }
@media (max-width: 560px) {
  .finding-sort-controls { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: var(--space-2); }
  .finding-select { width: 100%; }
  .reverse-sort { grid-column: 2; justify-self: start; max-width: 100%; }
}
</style>
