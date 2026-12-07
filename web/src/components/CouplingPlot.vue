<script setup lang="ts">
import { ElButton } from 'element-plus'
import { computed, ref } from 'vue'
import type { CouplingPair } from '../coupling-findings-types'
const props = defineProps<{ pairs: CouplingPair[]; selected: string | undefined; label: (id: string) => string }>()
const emit = defineEmits<{ select: [CouplingPair] }>()
const active = ref<string | null>(null), zoom = ref(false)
const maximum = computed(() => Math.max(100, ...props.pairs.map(pair => pair.n)))
const focused = computed(() => props.pairs.find(pair => pair.id === active.value) || props.pairs.find(pair => pair.id === props.selected) || props.pairs[0])
const domain = computed(() => {
  if (!zoom.value) return [-1, 1]
  const values = props.pairs.map(pair => pair.phi ?? 0), minimum = Math.min(...values), maximum = Math.max(...values)
  const padding = Math.max(.01, (maximum - minimum) * .1)
  return [Math.max(-1, minimum - padding), Math.min(1, maximum + padding)]
})
const ticks = computed(() => [domain.value[0], (domain.value[0] + domain.value[1]) / 2, domain.value[1]])
const x = (value: number | null) => 60 + ((value || 0) - domain.value[0]) / (domain.value[1] - domain.value[0]) * 520
const y = (value: number) => 248 - value / maximum.value * 220
function move(event: KeyboardEvent, index: number) {
  if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const offsets: Record<string, number> = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? props.pairs.length - 1 : (index + offsets[event.key] + props.pairs.length) % props.pairs.length
  const element = (event.currentTarget as Element).parentElement?.querySelectorAll<SVGElement>('[role="button"]')[next]
  element?.focus()
}
</script>

<template>
  <figure class="coupling-plot study-figure" data-testid="coupling-plot">
    <figcaption><strong>Association and evidence</strong><span>Vertical position: assessments answering both criteria Met or Unmet.</span></figcaption>
    <ElButton native-type="button" class="plot-zoom" data-testid="plot-zoom" :aria-pressed="zoom" @click="zoom = !zoom">{{ zoom ? 'Show full −1 to +1 range' : 'Focus on shown pairs' }}</ElButton>
    <svg viewBox="0 0 620 300" role="group" aria-label="Criterion pairs: association coefficient on the horizontal axis, comparable assessments on the vertical axis. Use arrow keys between points, then Enter to inspect.">
      <g class="plot-grid" aria-hidden="true"><line v-for="fraction in [0, .5, 1]" :key="fraction" x1="60" x2="580" :y1="y(maximum * fraction)" :y2="y(maximum * fraction)" /><line v-if="domain[0]! <= 0 && domain[1]! >= 0" :x1="x(0)" :x2="x(0)" y1="28" y2="248" /></g>
      <g class="plot-labels" aria-hidden="true"><text v-for="fraction in [0, .5, 1]" :key="fraction" x="51" :y="y(maximum * fraction) + 6" text-anchor="end">{{ Math.round(maximum * fraction).toLocaleString() }}</text><text v-for="tick in ticks" :key="tick" :x="x(tick)" y="277" text-anchor="middle">{{ tick > 0 ? '+' : '' }}{{ zoom ? tick.toFixed(3) : tick }}</text></g>
      <g class="plot-points" data-testid="plot-points"><circle data-testid="coupling-plot-point" v-for="(pair, index) in pairs" :key="pair.id" :cx="x(pair.phi)" :cy="y(pair.n)" :r="pair.id === selected ? 8 : 5" role="button" :tabindex="pair.id === focused?.id ? 0 : -1" :class="{ selected: pair.id === selected, active: pair.id === focused?.id }" :aria-label="`Inspect ${label(pair.a)} and ${label(pair.b)}: phi ${pair.phi?.toFixed(3) ?? 'undefined'}, ${pair.n} comparable assessments`" @mouseenter="active = pair.id" @focus="active = pair.id" @keydown="move($event, index)" @keydown.enter.prevent="emit('select', pair)" @keydown.space.prevent="emit('select', pair)" @click="emit('select', pair)"><title>{{ label(pair.a) }} ↔ {{ label(pair.b) }} · φ {{ pair.phi?.toFixed(3) }} · n={{ pair.n.toLocaleString() }}</title></circle></g>
    </svg>
    <p v-if="!zoom" class="axis-description" data-testid="axis-description"><span>← Opposite answers</span><strong>Association (phi)</strong><span>Same answers →</span></p><p v-else class="axis-description" data-testid="axis-description">Focused association scale (phi): {{ domain[0]!.toFixed(3) }} to {{ domain[1]!.toFixed(3) }}.</p>
    <p class="point-description" aria-live="polite"><template v-if="focused">{{ label(focused.a) }} ↔ {{ label(focused.b) }}: <strong>φ {{ focused.phi?.toFixed(3) ?? 'undefined' }}</strong>, {{ focused.n.toLocaleString() }} comparable assessments.</template></p>
    <p class="chart-help">Select a point to inspect it. Arrow keys move between points; the table below provides the same comparisons. This plot shows the currently returned ranking.</p>
  </figure>
</template>

<style scoped>
.plot-zoom { margin-top: var(--space-4); font: var(--type-caption); }
/* Override the application-wide icon height so the plot follows its viewBox. */
svg { display: block; width: 100%; height: auto; aspect-ratio: 620 / 300; max-height: 420px; overflow: visible; }
.plot-grid line { stroke: var(--rr-line); stroke-width: 1; }
.plot-labels { fill: var(--rr-muted); font: 15px var(--font-control); font-variant-numeric: tabular-nums; }
.plot-points circle { fill: var(--rr-chart-primary); fill-opacity: 1; stroke: var(--rr-surface); stroke-width: 1; cursor: pointer; }
.plot-points circle.active { stroke: var(--rr-ink); stroke-width: 2; }
.plot-points circle.selected { stroke: var(--rr-ink); stroke-width: 3; }
.plot-points circle:focus { outline: none; stroke: var(--rr-ink); stroke-width: 4; }
.axis-description { display: flex; justify-content: space-between; flex-wrap: wrap; gap: var(--space-2); font: var(--type-caption); margin: 0; }
.axis-description strong { font-weight: 600; }
.point-description { min-height: 2.6em; overflow-wrap: anywhere; margin: var(--space-4) 0 var(--space-3); padding: var(--space-3) var(--space-4); border-left: 2px solid var(--rr-accent); background: var(--rr-surface); font: var(--type-caption); font-variant-numeric: tabular-nums; }
.chart-help { color: var(--rr-muted); font: var(--type-caption); margin: 0; max-width: 85ch; }
@media (max-width: 500px) {
  .plot-labels { font-size: 24px; }
  .axis-description { font-size: .75rem; }
  .axis-description:has(strong) { display: grid; grid-template-columns: 1fr 1fr; }
  .axis-description strong { grid-column: 1 / -1; grid-row: 1; text-align: center; }
  .axis-description span:last-child { text-align: right; }
  .point-description { padding: var(--space-3); }
}
</style>
