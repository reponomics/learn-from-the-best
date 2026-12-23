<script setup lang="ts">
import { computed } from 'vue'
import { timestampLabel, timestampValue, type AnalysisTiming } from '../provenance'

const props = withDefaults(defineProps<{ timing: AnalysisTiming; analysis?: boolean }>(), { analysis: true })
const rows = computed(() => [
  { id: 'retrieval-start', label: 'Retrieval started', value: props.timing.acquisition_started_at },
  { id: 'retrieval-end', label: 'Retrieval ended', value: props.timing.acquisition_completed_at ?? props.timing.acquired_at },
])
</script>

<template>
  <div class="data-provenance" data-testid="data-provenance">
    <dl v-if="analysis" aria-label="Analysis time"><div><dt>Analyzed</dt><dd data-testid="analysis-time"><time v-if="timestampValue(timing.analysis_completed_at)" :datetime="timestampValue(timing.analysis_completed_at)">{{ timestampLabel(timing.analysis_completed_at) }}</time><span v-else>Not recorded</span></dd></div></dl>
    <div class="retrieval-details">
      <dl aria-label="Data retrieval times">
        <div v-for="row in rows" :key="row.label">
          <dt>{{ row.label }}</dt>
          <dd :data-testid="row.id"><time v-if="timestampValue(row.value)" :datetime="timestampValue(row.value)">{{ timestampLabel(row.value) }}</time><span v-else>Not recorded</span></dd>
        </div>
      </dl>
    </div>
  </div>
</template>

<style scoped>
.data-provenance { max-width: 100%; margin: 0; flex-shrink: 0; font: var(--type-caption); line-height: 1.5; font-variant-numeric: tabular-nums; }
dl { margin: 0; }
dl div { display: grid; grid-template-columns: 1fr; gap: var(--space-half); }
dt { color: var(--rr-muted); }
dd { margin: 0; color: var(--rr-ink); }
.data-provenance > dl + .retrieval-details { margin-top: var(--space-3); }
.retrieval-details dl div + div { margin-top: var(--space-3); }
</style>
