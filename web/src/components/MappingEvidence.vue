<script setup lang="ts">
import { ElButton } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import AssessmentLink from './AssessmentLink.vue'
import { confidenceLabel } from '../mapping-findings'
import type { MappingFilter, MappingOutcome, MappingPair, MappingProject } from '../mapping-findings-types'
defineProps<{ pair: MappingPair; filter: MappingFilter; projects: MappingProject[]; busy: boolean; error: string; total: number; hasMore: boolean }>()
const emit = defineEmits<{ filter: [MappingFilter]; more: []; retry: [] }>()
const outcomes: Record<string, string> = { agree: 'Agreement', disagree: 'Discrepancy', missing_target: 'Metal unanswered', no_source: 'Baseline unanswered', skipped: 'No qualifying inference' }
</script>

<template>
  <section class="mapping-evidence" data-testid="mapping-evidence" aria-labelledby="mapping-evidence-heading" :aria-busy="busy">
    <div class="evidence-controls"><h4 id="mapping-evidence-heading">Assessment evidence</h4><label>Inspect<FindingSelect data-testid="mapping-evidence-filter" :model-value="filter.outcome" @update:model-value="emit('filter', { outcome: $event as MappingOutcome })" id="mapping-evidence-filter" label="Inspect" :options="[{ value: 'disagree', label: 'Discrepancies' }, { value: 'agree', label: 'Agreements' }, { value: 'missing_target', label: 'Metal unanswered' }, { value: 'all', label: 'All answer combinations' }]" /></label></div>
    <p v-if="filter.source_status" class="matrix-filter" data-testid="matrix-filter">Selected cell: Baseline {{ filter.source_status }} / Metal {{ filter.target_status }}. <ElButton native-type="button" data-testid="mapping-clear-cell" @click="emit('filter', { outcome: 'all' })">Clear cell filter</ElButton></p>
    <p v-if="busy && !projects.length" role="status">Opening the assessments…</p>
    <div v-if="error" class="message" role="alert">{{ error }} <ElButton native-type="button" data-testid="mapping-evidence-retry" @click="emit('retry')">Retry evidence</ElButton></div>
    <p v-if="!busy && !error" class="evidence-status" data-testid="evidence-status" role="status">{{ total.toLocaleString() }} {{ total === 1 ? 'assessment' : 'assessments' }}<span v-if="total > projects.length">; showing {{ projects.length.toLocaleString() }}</span></p>
    <p v-if="!busy && !error && !projects.length">No assessments match this selection.</p>
    <ol class="mapping-evidence-list"><li v-for="project in projects" :key="project.id" class="mapping-evidence-entry" data-testid="mapping-evidence-entry">
      <header><h5><AssessmentLink :project-id="project.id">{{ project.name || `Project ${project.id}` }}</AssessmentLink></h5><span class="project-reference">No. {{ project.id }}</span><span class="outcome-label">{{ outcomes[project.outcome] || project.outcome }}</span></header>
      <p class="proposal-note">{{ project.expected && project.confidence ? `Proposed Metal answer: ${project.expected}. ${confidenceLabel(project.confidence)} confidence.` : 'No status proposal from this source answer.' }}<span v-if="project.marked"> A bracketed cross-reference connects these criteria.</span></p>
      <div class="answer-comparison" data-testid="answer-comparison">
        <section><h6>Baseline <strong>{{ project.source.status === '?' ? 'Unanswered' : project.source.status }}</strong></h6><p class="criterion-reference">{{ pair.source.label }}</p><p class="answer-text" data-testid="answer-text">{{ project.source.text || 'No explanation recorded.' }}</p><AssessmentLink :project-id="project.id" :criterion="pair.source.id" :level="pair.source.levels[0]" class="assessment-link" data-testid="assessment-link">View response ↗</AssessmentLink></section>
        <section><h6>Metal <strong>{{ project.target.status === '?' ? 'Unanswered' : project.target.status }}</strong></h6><p class="criterion-reference">{{ pair.target.label }}</p><p class="answer-text" data-testid="answer-text">{{ project.target.text || 'No explanation recorded.' }}</p><AssessmentLink :project-id="project.id" :criterion="pair.target.id" :level="pair.target.levels[0]" class="assessment-link" data-testid="assessment-link">View response ↗</AssessmentLink></section>
      </div>
    </li></ol>
    <div v-if="hasMore" class="evidence-more"><ElButton native-type="button" :disabled="busy" data-testid="mapping-evidence-more" @click="emit('more')">{{ busy ? 'Loading assessments…' : 'Load more assessments' }}</ElButton></div>
  </section>
</template>

<style scoped>
.mapping-evidence { margin-top: var(--space-5); padding-top: var(--space-5); border-top: 1px solid var(--rr-line-strong); }
.evidence-controls { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: var(--space-4); }
h4 { margin: 0; font: var(--type-heading); }
.evidence-controls label { display: flex; align-items: center; gap: var(--space-2); font: var(--type-caption); }
select { font: var(--type-caption); padding: var(--space-2); max-width: 100%; }
.matrix-filter, .evidence-status, .proposal-note { color: var(--rr-muted); }
.matrix-filter button { padding: 0; border: 0; background: none; color: var(--rr-accent); font: inherit; text-decoration: underline; }
.mapping-evidence-list { list-style: none; padding: 0; margin: 0; }
.mapping-evidence-entry { border-bottom: 1px solid var(--rr-line); padding: var(--space-5) 0; }
.mapping-evidence-entry header { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2) var(--space-4); }
h5 { margin: 0; font: var(--type-label); overflow-wrap: anywhere; }
h5 a { color: var(--rr-ink); }
.project-reference, .outcome-label, .criterion-reference, .assessment-link { font: var(--type-caption); }
.project-reference, .criterion-reference { color: var(--rr-muted); }
.proposal-note { margin: var(--space-2) 0 var(--space-4); font: var(--type-helper); }
.answer-comparison { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-5); }
.answer-comparison section { min-width: 0; }
h6 { margin: 0; font: var(--type-control); }
h6 strong { margin-left: var(--space-2); }
.criterion-reference { margin: var(--space-1) 0 var(--space-3); overflow-wrap: anywhere; }
.answer-text { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 0 var(--space-3); }
.evidence-more { text-align: center; margin-top: var(--space-5); }
@media (max-width: 600px) { .answer-comparison { grid-template-columns: 1fr; gap: var(--space-3); } }
</style>
