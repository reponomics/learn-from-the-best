<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { ElTooltip, type TooltipInstance } from 'element-plus'

const props = defineProps<{ projectId: number; criterion?: string; level?: string | null }>()
defineOptions({ inheritAttrs: false })
const caveat = 'Data may have changed since capture.'
const tooltip = ref<TooltipInstance>()
function dismiss(event: KeyboardEvent) { if (event.key === 'Escape') tooltip.value?.hide() }
function listen() { document.addEventListener('keydown', dismiss) }
function stopListening() { document.removeEventListener('keydown', dismiss) }
onBeforeUnmount(stopListening)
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
  <ElTooltip ref="tooltip" :trigger="['hover', 'focus']" :trigger-keys="[]" @before-show="listen" @hide="stopListening" :content="caveat" :show-after="120" :hide-after="0" :show-arrow="false" effect="light" popper-class="assessment-tooltip">
    <a v-bind="$attrs" :href="source" :aria-description="`${caveat} Opens in a new tab.`" target="_blank" rel="noopener noreferrer" class="assessment-source">
      <slot />
    </a>
  </ElTooltip>
</template>
