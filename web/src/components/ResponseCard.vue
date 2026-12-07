<script setup lang="ts">
import { ElButton } from 'element-plus'
import { computed, ref } from 'vue'
import type { Answer, Criterion, Project } from '../types'
import CriterionDetails from './CriterionDetails.vue'
import HighlightedText from './HighlightedText.vue'
import AssessmentLink from './AssessmentLink.vue'
import AttributionTooltip from './AttributionTooltip.vue'
import FilterIcon from './FilterIcon.vue'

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
      <AssessmentLink data-testid="response-source" aria-label="View response" :project-id="row.project_id" :criterion="row.criterion" :level="row.level"><span class="response-verb">View </span><span class="response-noun">response</span> ↗</AssessmentLink>
      <AttributionTooltip v-if="row.text?.trim() && row.project_entry_attribution?.trim()" :text="row.project_entry_attribution" />
      <div class="filter-actions">
        <ElButton data-testid="response-filter-criterion" :aria-label="`Filter by criterion: ${row.criterion}`" @click="filterCriterion"><FilterIcon class="filter-action-icon" /><span class="filter-verb">Filter&nbsp;</span><span class="filter-object">criterion</span></ElButton>
        <ElButton data-testid="response-filter-project" :aria-label="`Filter by project: ${projectName}`" @click="filterProject"><FilterIcon class="filter-action-icon" /><span class="filter-verb">Filter&nbsp;</span><span class="filter-object">project</span></ElButton>
      </div>
    </footer>
  </article>
</template>

<style scoped>
.response-card { position: relative; min-width: 0; background: var(--rr-surface); border-radius: var(--card-radius); border: 1px solid var(--rr-line); padding: var(--space-5) var(--card-inset); }
.response-header { display: flex; align-items: baseline; flex-wrap: wrap; gap: var(--space-2) var(--space-4); padding-bottom: var(--space-2); border-bottom: 1px solid var(--rr-line); }
h3 { margin: 0; font: var(--type-label); overflow-wrap: anywhere; }
h3 a { color: var(--rr-ink); text-decoration: none; }
h3 a:hover { text-decoration: underline; }
.project-number { font: var(--type-control); color: var(--rr-muted); white-space: nowrap; }
.answer-status { margin-left: auto; font: 600 .6875rem/1.5 var(--font-control); letter-spacing: var(--tracking-label); text-transform: uppercase; border: 1px solid currentColor; border-radius: 2px; padding: var(--space-half) var(--space-2) 1px; color: var(--rr-muted); }
.answer-status.met { color: var(--rr-positive); background: var(--rr-positive-bg); }
.answer-status.unmet { color: var(--rr-warning); background: var(--rr-warning-bg); border-style: double; border-width: 3px; }
.answer-status.na { border-style: dashed; }
.response-body { min-width: 0; }
.assessment-context { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-4); margin-bottom: var(--space-3); font: var(--type-control); }
.response-actions { padding-top: var(--space-3); border-top: 1px solid var(--rr-line); display: flex; align-items: baseline; flex-wrap: wrap; gap: var(--space-3) var(--space-4); margin-top: var(--space-4); font: var(--type-caption); }
.response-actions a { text-underline-offset: 3px; }
.filter-actions { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); margin-left: auto; }
.filter-action-icon { display: none; }
.empty-response { margin: 0 calc(-1 * var(--card-inset)); padding: 0 var(--card-inset) 1px; font: var(--type-body); color: var(--rr-muted); }
@media (max-width: 600px) {
  .response-header { gap: var(--space-2) var(--space-3); }
  h3 { flex-basis: 100%; }
  .response-actions { align-items: center; flex-wrap: nowrap; gap: 4px; font-size: 14px; }
  .response-actions :deep(.assessment-source) { white-space: nowrap; display: inline-flex; align-items: center; min-height: 44px; flex-shrink: 0; column-gap: 2px; }
  .response-verb { white-space: pre; }
  .filter-actions { margin-left: auto; flex-wrap: nowrap; gap: 4px; }
  .filter-actions .el-button { padding-inline: 4px; font-size: 14px; }
  .filter-action-icon { display: inline-block; width: 12px; height: 12px; margin-right: 2px; }
  .filter-verb { display: none; }
  .filter-object { text-transform: capitalize; }
}
@media (max-width: 360px) {
  .response-actions, .filter-actions .el-button { font-size: 13px; }
  .response-verb { display: none; }
  .response-noun { text-transform: capitalize; }
}
</style>
