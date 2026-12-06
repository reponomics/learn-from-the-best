<script setup lang="ts">
import { computed } from 'vue'
import { ElSlider } from 'element-plus'
import type { Range } from '../types'
const props = defineProps<{ modelValue: Range | null; label: string; gold?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [Range | null] }>()
const range = computed<Range>(() => props.modelValue || [0, 300])
const marks = computed(() => ({ 0: '0', 100: props.gold ? 'Passing' : 'L1', 200: props.gold ? 'Silver' : 'L2', 300: props.gold ? 'Gold' : 'L3' }))
const percentage = (value: number) => `${value}%`
</script>
<template>
  <div class="progress-filter" role="group" :aria-label="`${label} progress`">
    <div class="progress-label"><strong>{{ label }}</strong><span>{{ `${range[0]}–${range[1]}%` }}</span></div>
    <ElSlider data-testid="progress-range" :model-value="range" range :min="0" :max="300" :marks="marks" :range-start-label="`Minimum ${label} progress`" :range-end-label="`Maximum ${label} progress`" :format-tooltip="percentage" :format-value-text="percentage" @update:model-value="emit('update:modelValue', $event as Range)" />
  </div>
</template>
<style scoped>
.progress-filter { display: grid; grid-template-columns: var(--filter-label-width, 88px) minmax(0, 1fr); gap: var(--filter-row-gap, var(--space-3)); align-items: start; min-width: 0; font: var(--type-control); padding-bottom: var(--space-4); }
.progress-label { display: grid; }
.progress-label span { font: var(--type-caption); white-space: nowrap; }
.progress-filter :deep(.el-slider) { width: calc(100% - 20px); margin-inline: 10px; }
.progress-filter :deep(.el-slider__marks-text) { margin-top: 12px; font: var(--type-caption); color: var(--rr-muted); }
.progress-filter :deep(.el-slider__marks-text:first-child) { transform: none; }
.progress-filter :deep(.el-slider__marks-text:last-child) { transform: translateX(-100%); }
@media (max-width: 480px) {
  .progress-filter { grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
  .progress-label { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-2); }
}
</style>
