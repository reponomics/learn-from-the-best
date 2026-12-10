<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import { ElButton, ElCheckbox } from 'element-plus'
import { criterionLabel, reasonLabel } from '../findings'
import type { FindingLevel, FindingProject, FindingRow } from '../findings-types'
import FindingSelect from './FindingSelect.vue'
import AssessmentLink from './AssessmentLink.vue'
defineProps<{
  row: FindingRow; level: FindingLevel; projects: FindingProject[]; busy: boolean; error: string;
  total: number; hasMore: boolean; reason: string; sole: boolean;
}>()
const emit = defineEmits<{
  close: []; filter: [{ reason: string; sole: boolean }]; more: []; retry: [];
}>()
</script>

<template>
  <section class="finding-evidence" data-testid="finding-evidence" aria-labelledby="finding-evidence-heading" :aria-busy="busy">
    <header class="evidence-heading">
      <div><h3 id="finding-evidence-heading">{{ criterionLabel(row.criterion) }}</h3></div>
      <ElButton native-type="button" class="quiet-button" data-testid="evidence-close" @click="emit('close')">Close evidence</ElButton>
    </header>
    <p class="criterion-wording">{{ criterionDescription(row.description, row.rules) }}</p>
    <div class="evidence-filters">
      <label>Reason
        <FindingSelect id="evidence-reason" label="Reason" data-testid="evidence-reason" :model-value="reason" :options="[{ value: '', label: 'All reasons' }, ...Object.entries(row.reasons).map(([value, count]) => ({ value, label: `${reasonLabel(value)} (${count})` }))]" @update:model-value="emit('filter', { reason: $event, sole })" />
      </label>
      <ElCheckbox class="sole-filter" data-testid="evidence-sole" :model-value="sole" @update:model-value="emit('filter', { reason, sole: Boolean($event) })">Only remaining condition</ElCheckbox>
    </div>
    <p v-if="busy && !projects.length" role="status" class="evidence-status" data-testid="evidence-status">Opening the assessments…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton native-type="button" data-testid="evidence-retry" @click="emit('retry')">Retry evidence</ElButton></div>
    <p v-if="!busy && !error" class="evidence-status" data-testid="evidence-status" role="status">{{ total.toLocaleString() }} {{ total === 1 ? 'assessment' : 'assessments' }}<span v-if="total > projects.length">; showing {{ projects.length.toLocaleString() }}</span></p>
    <p v-if="!busy && !error && !projects.length" class="evidence-empty" data-testid="evidence-empty">No assessments match these evidence filters. Try all reasons or include projects with other remaining conditions.</p>
    <ol class="evidence-list">
      <li v-for="project in projects" :key="project.id" class="evidence-entry" data-testid="evidence-entry">
        <header>
          <h4><AssessmentLink :project-id="project.id">{{ project.name || `Project ${project.id}` }}</AssessmentLink></h4>
          <span class="project-reference">No. {{ project.id }}</span>
        </header>
        <p class="evidence-record"><span>{{ reasonLabel(project.reason) }}</span><span>{{ project.percentage }}% complete</span><span>{{ project.remaining }} {{ project.remaining === 1 ? 'condition' : 'conditions' }} remaining</span></p>
        <p class="recorded-status">Recorded answer: <strong>{{ project.status }}</strong></p>
        <p v-if="project.text?.trim()" class="evidence-text" data-testid="evidence-text">{{ project.text }}</p>
        <p v-else class="evidence-text empty-explanation" data-testid="evidence-text">No justification provided.</p>
        <AssessmentLink :project-id="project.id" :criterion="row.criterion" :level="level" class="assessment-link" data-testid="evidence-response-link">View response ↗</AssessmentLink>
      </li>
    </ol>
    <div v-if="hasMore" class="evidence-more"><ElButton native-type="button" :disabled="busy" data-testid="evidence-more" @click="emit('more')">{{ busy ? 'Loading assessments…' : 'Load more assessments' }}</ElButton></div>
  </section>
</template>

<style scoped>
.finding-evidence { margin-top: var(--space-6); padding-top: var(--space-5); border-top: 3px solid var(--rr-rule); scroll-margin-top: var(--space-4); }
.evidence-heading { display: flex; justify-content: space-between; align-items: start; gap: var(--space-4); }
h3 { margin: 0; font: var(--type-title); }
.quiet-button { flex-shrink: 0; padding: var(--space-1) var(--space-2); font: var(--type-caption); }
.criterion-wording { max-width: 70ch; margin: var(--space-4) 0; }
.evidence-filters { display: flex; flex-wrap: wrap; gap: var(--space-3) var(--space-5); align-items: center; padding: var(--space-3) 0; border-block: 1px solid var(--rr-line); }
.evidence-filters label { display: flex; gap: var(--space-2); align-items: center; font: var(--type-control); }
.evidence-filters .finding-select { width: min(22rem, 100%); }
.sole-filter { cursor: pointer; }
.evidence-status { margin: var(--space-4) 0; color: var(--rr-muted); }
.evidence-list { list-style: none; padding: 0; margin: 0; }
.evidence-entry { border-bottom: 1px solid var(--rr-line); padding: var(--space-5) 0; }
.evidence-entry:first-child { padding-top: var(--space-2); }
.evidence-entry header { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2) var(--space-4); }
h4 { margin: 0; font: var(--type-label); overflow-wrap: anywhere; }
h4 a { color: var(--rr-ink); }
.project-reference { font: var(--type-caption); color: var(--rr-muted); white-space: nowrap; }
.evidence-record { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); margin: var(--space-2) 0; color: var(--rr-muted); font: var(--type-helper); }
.recorded-status { margin: var(--space-2) 0; font: var(--type-caption); }
.evidence-text { white-space: pre-wrap; overflow-wrap: anywhere; margin: var(--space-3) 0; max-width: 75ch; }
.empty-explanation { color: var(--rr-muted); font-style: italic; }
.assessment-link { font: var(--type-caption); }
.evidence-more { margin-top: var(--space-5); text-align: center; }
@media (max-width: 600px) {
  .evidence-heading { flex-wrap: wrap; }
  .evidence-filters { align-items: start; }
  .evidence-filters label:first-child { flex-direction: column; align-items: start; width: 100%; }
  .evidence-filters .finding-select { width: 100%; }
}
</style>
