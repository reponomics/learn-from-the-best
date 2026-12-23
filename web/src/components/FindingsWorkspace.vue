<script setup lang="ts">
import { ref, watch } from 'vue'
import FindingsIndex from './FindingsIndex.vue'
import FindingSelect from './FindingSelect.vue'
import FindingsView from './FindingsView.vue'
import LanguageFindings from './LanguageFindings.vue'
import MappingFindings from './MappingFindings.vue'
import CouplingFindings from './CouplingFindings.vue'
import MentionFindings from './MentionFindings.vue'
import MissingUrlFindings from './MissingUrlFindings.vue'
import type { FindingPage } from '../findings-types'
import { visibleFindingStudies } from '../finding-studies'
import type { Selection } from '../types'
import type { LanguageResponseSelection } from '../language-response-selection'

const props = defineProps<{ study: FindingPage }>()
const emit = defineEmits<{ select: [FindingPage]; responses: [Selection]; 'language-responses': [LanguageResponseSelection] }>()
const studyOptions: { value: FindingPage; label: string }[] = [
  { value: 'overview', label: 'Overview' },
  ...visibleFindingStudies.map(item => ({ value: item.id, label: item.title })),
]
const visited = ref({ requirements: false, 'baseline-requirements': false, languages: false, mappings: false, coupling: false, mentions: false, 'missing-urls': false })
watch(() => props.study, study => { if (study !== 'overview') visited.value[study] = true }, { immediate: true })
</script>

<template>
  <div class="findings-workspace">
    <nav class="study-navigation" aria-label="Research studies">
      <a href="#findings" :aria-current="study === 'overview' ? 'page' : undefined">All studies</a>
      <a v-for="(item, index) in visibleFindingStudies" :key="item.id" :href="`#findings/${item.id}`" :aria-current="study === item.id ? 'page' : undefined"><span aria-hidden="true">0{{ index + 1 }}</span>{{ item.shortTitle }}</a>
    </nav>
    <div class="study-selector">
      <label for="finding-study">Study</label>
      <FindingSelect data-testid="finding-study" id="finding-study" class="study-select" label="Study" :model-value="study" :options="studyOptions" @update:model-value="emit('select', $event)" />
    </div>
    <div id="selected-study" tabindex="-1">
      <FindingsIndex v-if="study === 'overview'" />
      <div v-show="study === 'requirements'"><FindingsView v-if="visited.requirements" @responses="emit('responses', $event)" /></div>
      <div v-show="study === 'baseline-requirements'"><FindingsView v-if="visited['baseline-requirements']" study="baseline-requirements" @responses="emit('responses', $event)" /></div>
      <div v-show="study === 'languages'"><LanguageFindings v-if="visited.languages" @language-responses="emit('language-responses', $event)" /></div>
      <div v-show="study === 'mappings'"><MappingFindings v-if="visited.mappings" /></div>
      <div v-show="study === 'coupling'"><CouplingFindings v-if="visited.coupling" /></div>
      <div v-show="study === 'mentions'"><MentionFindings v-if="visited.mentions" /></div>
      <div v-show="study === 'missing-urls'"><MissingUrlFindings v-if="visited['missing-urls']" @responses="emit('responses', $event)" /></div>
    </div>
  </div>
</template>

<style scoped>
.findings-workspace { background: var(--rr-surface); border: 1px solid var(--rr-line); border-radius: var(--card-radius); }
.study-navigation { display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-5); padding: var(--space-4) var(--space-6); border-bottom: 1px solid var(--rr-line); background: var(--rr-blue-50); }
.study-navigation a { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 32px; border-bottom: 1px solid transparent; color: var(--rr-muted); text-decoration: none; font: var(--type-caption); }
.study-navigation a span { font-size: .625rem; font-variant-numeric: tabular-nums; }
.study-navigation a[aria-current], .study-navigation a:hover { color: var(--rr-accent); border-bottom-color: currentColor; }
.study-navigation a[aria-current] { font-weight: 700; }
.study-selector { display: none; align-items: center; flex-wrap: wrap; gap: var(--space-4); margin: 0 var(--space-5); padding: var(--space-4) 0; border-bottom: 1px solid var(--rr-line); }
.study-selector label { font: 600 .875rem/1.4 var(--font-control); color: var(--rr-muted); }
.study-select { min-width: 0; width: min(100%, 26rem); }
#selected-study { outline: none; }
#selected-study :deep(.findings-view), #selected-study :deep(.language-findings), #selected-study :deep(.mapping-findings), #selected-study :deep(.coupling-findings), #selected-study :deep(.mention-findings) { box-shadow: none; }
@media (max-width: 600px) {
  .study-navigation { display: none; }
  .study-selector { display: flex; margin: 0 var(--space-4); gap: var(--space-2); }
  .study-select { flex: 1; }
}
</style>
