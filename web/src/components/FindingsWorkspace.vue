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
import { findingStudies } from '../finding-studies'

const props = defineProps<{ study: FindingPage }>()
const emit = defineEmits<{ select: [FindingPage] }>()
const studyOptions: { value: FindingPage; label: string }[] = [
  { value: 'overview', label: 'Overview' },
  ...findingStudies.map(item => ({ value: item.id, label: item.title })),
]
const visited = ref({ requirements: false, languages: false, mappings: false, coupling: false, mentions: false, 'missing-urls': false })
watch(() => props.study, study => { if (study !== 'overview') visited.value[study] = true }, { immediate: true })
</script>

<template>
  <div class="findings-workspace">
    <div class="study-selector">
      <label for="finding-study">Study</label>
      <FindingSelect data-testid="finding-study" id="finding-study" class="study-select" label="Study" :model-value="study" :options="studyOptions" @update:model-value="emit('select', $event)" />
    </div>
    <div id="selected-study">
      <FindingsIndex v-if="study === 'overview'" />
      <div v-show="study === 'requirements'"><FindingsView v-if="visited.requirements" /></div>
      <div v-show="study === 'languages'"><LanguageFindings v-if="visited.languages" /></div>
      <div v-show="study === 'mappings'"><MappingFindings v-if="visited.mappings" /></div>
      <div v-show="study === 'coupling'"><CouplingFindings v-if="visited.coupling" /></div>
      <div v-show="study === 'mentions'"><MentionFindings v-if="visited.mentions" /></div>
      <div v-show="study === 'missing-urls'"><MissingUrlFindings v-if="visited['missing-urls']" /></div>
    </div>
  </div>
</template>

<style scoped>
.findings-workspace { background: var(--rr-surface); border-radius: 0 0 4px 4px; box-shadow: var(--rr-shadow); }
.study-selector { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-4); margin: 0 var(--space-5); padding: var(--space-4) 0; border-bottom: 1px solid var(--rr-line); }
.study-selector label { font: 600 .875rem/1.4 var(--font-control); color: var(--rr-muted); }
.study-select { min-width: 0; width: min(100%, 26rem); }
#selected-study :deep(.findings-view), #selected-study :deep(.language-findings), #selected-study :deep(.mapping-findings), #selected-study :deep(.coupling-findings), #selected-study :deep(.mention-findings) { box-shadow: none; }
@media (max-width: 600px) {
  .study-selector { margin: 0 var(--space-4); gap: var(--space-2); }
  .study-select { flex: 1; }
}
</style>
