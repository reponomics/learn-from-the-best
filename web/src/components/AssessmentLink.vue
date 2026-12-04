<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId } from 'vue'

const props = defineProps<{ projectId: number; criterion?: string; level?: string | null }>()
const descriptionId = useId()
const caveat = 'Data may have changed since capture.'
const hovered = ref(false), focused = ref(false), dismissed = ref(false)
const visible = computed(() => (hovered.value || focused.value) && !dismissed.value)

function dismiss(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    dismissed.value = true
    document.removeEventListener('keydown', dismiss)
  }
}

function activate(kind: 'hover' | 'focus', active: boolean) {
  if (kind === 'hover') hovered.value = active
  else focused.value = active
  if (active) {
    dismissed.value = false
    document.addEventListener('keydown', dismiss)
  } else if (!hovered.value && !focused.value) document.removeEventListener('keydown', dismiss)
}
onBeforeUnmount(() => document.removeEventListener('keydown', dismiss))
const sections = new Set(['passing', 'silver', 'gold', 'baseline-1', 'baseline-2', 'baseline-3'])
const source = computed(() => {
  const assessment = `https://www.bestpractices.dev/en/projects/${encodeURIComponent(props.projectId)}`
  // Retired or uncatalogued criteria have no known section to link to.
  if (!props.level || !sections.has(props.level)) return assessment
  const criterion = props.criterion?.replace(/^OSPS-([A-Z]+)-(\d+)\.(\d+)$/i, 'osps_$1_$2_$3').toLowerCase()
  return `${assessment}/${props.level}${criterion ? `#${encodeURIComponent(criterion)}` : ''}`
})
</script>

<template>
  <a :href="source" :aria-describedby="descriptionId" target="_blank" rel="noopener noreferrer" class="assessment-source"
    @mouseenter="activate('hover', true)" @mouseleave="activate('hover', false)" @focus="activate('focus', true)" @blur="activate('focus', false)">
    <slot /><span :id="descriptionId" hidden>{{ caveat }} Opens in a new tab.</span>
    <span v-if="visible" class="assessment-tooltip" data-testid="assessment-tooltip" aria-hidden="true"><span>{{ caveat }}</span></span>
  </a>
</template>

<style scoped>
.assessment-source { position: relative; }
.assessment-tooltip { position: absolute; z-index: 20; top: 100%; left: 0; padding-top: 4px; width: max-content; max-width: min(26ch, calc(100vw - 2rem)); font: var(--weight-regular) .8125rem/1.125rem var(--font-serif); letter-spacing: normal; text-transform: none; text-align: left; white-space: normal; cursor: default; }
.assessment-tooltip > span { display: block; padding: 3px 6px; border: 1px solid var(--rr-line); border-radius: 3px; color: var(--rr-muted); background: color-mix(in srgb, var(--rr-sunk) 94%, transparent); box-shadow: 0 1px 3px rgb(58 38 18 / 8%); }
</style>
