<script setup lang="ts">
import { computed } from 'vue'
import type { Range } from '../types'
const props = defineProps<{ modelValue: Range | null; label: string; gold?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [Range | null] }>()
const range = computed<Range>(() => props.modelValue || [0, 300])
function set(index: number, value: number) {
  const r: Range = [...range.value]
  r[index] = Math.max(0, Math.min(300, Math.round(value)))
  if (index === 0) r[1] = Math.max(r[0], r[1]); else r[0] = Math.min(r[0], r[1])
  emit('update:modelValue', r)
}
</script>
<template>
  <div class="progress-filter" role="group" :aria-label="`${label} progress`">
    <div class="progress-label"><strong>{{ label }}</strong><span>{{ `${range[0]}–${range[1]}%` }}</span></div>
    <div class="dual-range" :style="{ '--lo': `${range[0] / 3}%`, '--hi': `${range[1] / 3}%` }">
      <span class="range-track"><i /></span>
      <input type="range" data-testid="progress-min" :aria-label="`Minimum ${label} progress`" min="0" max="300" :value="range[0]" @input="set(0, Number(($event.target as HTMLInputElement).value))">
      <input type="range" data-testid="progress-max" :aria-label="`Maximum ${label} progress`" min="0" max="300" :value="range[1]" @input="set(1, Number(($event.target as HTMLInputElement).value))">
      <div class="range-ticks" aria-hidden="true"><span>0</span><span data-percent="100"><b>{{ gold ? 'Passing' : 'L1' }}</b></span><span data-percent="200"><b>{{ gold ? 'Silver' : 'L2' }}</b></span><span data-percent="300"><b>{{ gold ? 'Gold' : 'L3' }}</b></span></div>
    </div>
  </div>
</template>
<style scoped>
.progress-filter { display: grid; grid-template-columns: var(--filter-label-width, 88px) minmax(0, 1fr); gap: var(--filter-row-gap, var(--space-3)); align-items: start; min-width: 0; font: var(--type-control); }
.progress-label { display: grid; }
.progress-label span { font: var(--type-caption); white-space: nowrap; }
.dual-range { position: relative; padding-top: var(--space-4); margin: 0; }
.range-track { position: absolute; left: 8px; right: 8px; top: 8px; height: 3px; background: var(--rr-line); }
.range-track i { position: absolute; inset: 0 calc(100% - var(--hi)) 0 var(--lo); background: var(--rr-accent); }
.dual-range input[type=range] { position: absolute; inset: 0 0 auto; width: 100%; height: 19px; margin: 0; padding: 0; border: 0; border-radius: 0; background: none; pointer-events: none; appearance: none; }
.dual-range input::-webkit-slider-runnable-track { background: none; height: 19px; }
.dual-range input::-moz-range-track { background: none; }
.dual-range input::-webkit-slider-thumb { appearance: none; pointer-events: auto; width: 16px; height: 16px; margin-top: 1px; border-radius: 50%; background: var(--rr-surface); border: 3px solid var(--rr-accent); cursor: grab; }
.dual-range input::-moz-range-thumb { pointer-events: auto; width: 10px; height: 10px; border-radius: 50%; background: var(--rr-surface); border: 3px solid var(--rr-accent); cursor: grab; }
.dual-range input:focus-visible { outline: none; }
.dual-range input:focus-visible::-webkit-slider-thumb { outline: 2px solid #215b9c; outline-offset: 2px; }
.dual-range input:focus-visible::-moz-range-thumb { outline: 2px solid #215b9c; outline-offset: 2px; }
.range-ticks { position: relative; height: calc(1lh + var(--space-3)); margin: 0 8px; font: var(--type-caption); color: var(--rr-muted); }
.range-ticks span { position: absolute; padding-top: var(--space-3); white-space: nowrap; transform: translateX(-50%); }
.range-ticks span::before { content: ''; position: absolute; top: 0; left: 50%; width: 2px; height: var(--space-2); background: var(--rr-muted); transform: translateX(-50%); }
.range-ticks span:first-child { left: 0; transform: none; }
.range-ticks span:first-child::before { left: 0; }
.range-ticks span:nth-child(2) { left: calc(100% / 3); }
.range-ticks span:nth-child(3) { left: calc(200% / 3); }
.range-ticks span:last-child { left: 100%; transform: translateX(-100%); }
.range-ticks span:last-child::before { left: 100%; }
.range-ticks b { font-weight: inherit; }
@media (max-width: 480px) {
  .progress-filter { grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
  .progress-label { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-2); }
}
</style>
