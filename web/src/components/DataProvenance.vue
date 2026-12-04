<script setup lang="ts">
import { computed } from 'vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { timestampLabel, timestampValue, type AnalysisTiming } from '../provenance'

const props = withDefaults(defineProps<{ timing: AnalysisTiming; analysis?: boolean }>(), { analysis: true })
const rows = computed(() => [
  { id: 'retrieval-start', label: 'Retrieval started', value: props.timing.acquisition_started_at },
  { id: 'retrieval-end', label: 'Retrieval ended', value: props.timing.acquisition_completed_at ?? props.timing.acquired_at },
])
</script>

<template>
  <div class="data-provenance" data-testid="data-provenance">
    <dl v-if="analysis" aria-label="Analysis time"><div><dt>Analyzed</dt><dd data-testid="analysis-time"><time v-if="timestampValue(timing.analysis_completed_at)" :datetime="timestampValue(timing.analysis_completed_at)">{{ timestampLabel(timing.analysis_completed_at, false) }}</time><span v-else>Not recorded</span></dd></div></dl>
    <component :is="analysis ? AnimatedDisclosure : 'div'" :label="analysis ? 'Data retrieval' : undefined" class="retrieval-details">
      <dl aria-label="Data retrieval times">
        <div v-for="row in rows" :key="row.label">
          <dt>{{ row.label }}</dt>
          <dd :data-testid="row.id"><time v-if="timestampValue(row.value)" :datetime="timestampValue(row.value)">{{ timestampLabel(row.value) }}</time><span v-else>Not recorded</span></dd>
        </div>
      </dl>
    </component>
  </div>
</template>

<style scoped>
.data-provenance { width: max-content; max-width: 100%; margin: 0; flex-shrink: 0; font: var(--type-caption); line-height: 1.5; }
dl { margin: 0; }
dl div { display: grid; grid-template-columns: auto 1fr; gap: var(--space-3); }
dt { color: var(--rr-muted); }
dd { margin: 0; color: var(--rr-ink); }
.retrieval-details :deep(summary) { color: var(--rr-muted); font: inherit; }
.retrieval-details { margin-top: var(--space-1); }
details dl { margin-top: var(--space-2); }
.retrieval-details dl div { grid-template-columns: 1fr; gap: 0; }
.retrieval-details dl div + div { margin-top: var(--space-2); }
@media (max-width: 500px) { dl div { grid-template-columns: 1fr; gap: 0; margin-bottom: var(--space-2); } }
</style>
