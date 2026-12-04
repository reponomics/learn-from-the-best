<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Answer, Criterion, Project } from '../types'
import CriterionDetails from './CriterionDetails.vue'
import HighlightedText from './HighlightedText.vue'
import AssessmentLink from './AssessmentLink.vue'

const props = withDefaults(defineProps<{ row: Answer; query?: string }>(), { query: '' })
const emit = defineEmits<{ project: [Project]; criterion: [Criterion] }>()
const expanded = ref(false)
const projectName = computed(() => props.row.project_name || `Project ${props.row.project_id}`)
const status = computed(() => props.row.status_label || props.row.status || 'No status')
const level = computed(() => [props.row.level_label, ...(props.row.also_levels || [])].filter(Boolean).join(' / '))
function filterProject() {
  emit('project', { id: props.row.project_id, name: projectName.value, repo_url: props.row.repo_url })
}
function filterCriterion() {
  emit('criterion', { id: props.row.criterion, track: props.row.track, level: props.row.level })
}
</script>

<template>
  <article class="response-card" data-testid="response-card">
    <header class="response-header">
      <h3><AssessmentLink data-testid="response-project-source" :project-id="row.project_id">{{ projectName }}</AssessmentLink></h3>
      <span class="project-number" data-testid="response-project-id" :aria-label="`Project ID ${row.project_id}`">No. {{ row.project_id }}</span>
      <span class="answer-status" data-testid="response-status" :class="{ met: status === 'Met', unmet: status === 'Unmet', na: status === 'N/A' }">{{ status }}</span>
    </header>
    <div class="response-body">
      <CriterionDetails :criterion="row.criterion">
        <div class="assessment-context"><span>{{ row.track_label || row.track }}</span><span v-if="level">{{ level }}</span><span v-if="row.category">{{ row.category }}</span></div>
      </CriterionDetails>
      <HighlightedText v-if="row.text?.trim()" :text="row.text" :query="query" :expanded="expanded" @update:expanded="expanded = $event" />
      <p v-else class="empty-response">No justification provided.</p>
    </div>
    <footer class="response-actions">
      <AssessmentLink data-testid="response-source" :project-id="row.project_id" :criterion="row.criterion" :level="row.level">View response ↗</AssessmentLink>
      <div class="filter-actions">
        <button type="button" data-testid="response-filter-criterion" :aria-label="`Filter by criterion: ${row.criterion}`" @click="filterCriterion">Filter criterion</button>
        <button type="button" data-testid="response-filter-project" :aria-label="`Filter by project: ${projectName}`" @click="filterProject">Filter project</button>
      </div>
    </footer>
    <span class="card-hole" aria-hidden="true"></span>
  </article>
</template>

<style scoped>
.response-card { position: relative; min-width: 0; background: var(--rr-surface); border-radius: 4px; box-shadow: 0 1px 0 #d4c6a8, 0 12px 24px -16px rgb(58 38 18 / 50%); padding: var(--space-4) var(--card-inset) var(--space-6); }
.response-header { display: flex; align-items: baseline; flex-wrap: wrap; gap: var(--space-2) var(--space-4); padding-bottom: var(--space-2); border-bottom: 2px solid var(--rr-rule); }
h3 { margin: 0; font: var(--type-label); overflow-wrap: anywhere; }
h3 a { color: var(--rr-ink); text-decoration: none; }
h3 a:hover { text-decoration: underline; }
.project-number { font: var(--type-control); color: var(--rr-muted); white-space: nowrap; }
.answer-status { margin-left: auto; font: var(--type-label); letter-spacing: var(--tracking-label); text-transform: uppercase; border: 2px solid currentColor; border-radius: 2px; padding: var(--space-half) var(--space-2) 1px; color: var(--rr-muted); }
.answer-status.met { color: #2e5a37; }
.answer-status.unmet { color: var(--rr-accent); border-style: double; border-width: 3px; }
.answer-status.na { border-style: dashed; }
.response-body { min-width: 0; }
.assessment-context { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); margin-bottom: var(--space-3); font: var(--type-control); }
.response-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-3) var(--space-4); margin-top: var(--space-3); font: var(--type-control); }
.response-actions a { text-underline-offset: 3px; }
.filter-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); margin-left: auto; }
.filter-actions button { font: var(--type-control); color: var(--rr-ink); background: var(--rr-surface); border: 1px solid #86735f; border-radius: 2px; padding: var(--space-1) var(--space-2); cursor: pointer; }
.filter-actions button:hover { background: #f4eee0; }
.empty-response { margin: 0 calc(-1 * var(--card-inset)); padding: 0 var(--card-inset) 1px; font: var(--type-body); background-image: repeating-linear-gradient(to bottom, transparent 0, transparent calc(1lh - 1px), var(--rr-faint) calc(1lh - 1px), var(--rr-faint) 1lh); }
.card-hole { position: absolute; left: 50%; bottom: 10px; width: 14px; height: 14px; margin-left: -7px; border-radius: 50%; background: var(--rr-ground); box-shadow: inset 0 1px 2px rgb(58 38 18 / 35%); }
@media (max-width: 600px) {
  .response-header { gap: var(--space-2) var(--space-3); }
  h3 { flex-basis: 100%; }
  .filter-actions { margin-left: 0; }
  .response-actions { align-items: flex-start; }
}
</style>
