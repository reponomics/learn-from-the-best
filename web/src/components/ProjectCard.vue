<script setup lang="ts">
import { ElButton } from 'element-plus'
import { computed } from 'vue'
import type { Condition, Criterion, Project } from '../types'
import ResponseCard from './ResponseCard.vue'
import AssessmentLink from './AssessmentLink.vue'

const props = defineProps<{ project: Project; conditions: Condition[] }>()
const emit = defineEmits<{ project: [Project]; criterion: [Criterion] }>()
const answers = computed(() => (props.project.evidence || []).map(answer => ({
  ...answer, project_id: props.project.id, project_name: props.project.name,
  repo_url: props.project.repo_url || '',
  project_entry_attribution: answer.project_entry_attribution ?? props.project.project_entry_attribution,
})))
</script>

<template>
  <article class="project-card" data-testid="project-card">
    <header class="project-header">
      <div><h2>{{ project.name || `Project ${project.id}` }}</h2><span class="project-number" :aria-label="`Project ID ${project.id}`">No. {{ project.id }}</span><p v-if="conditions.length">Matches {{ conditions.length }} {{ conditions.length === 1 ? 'condition' : 'conditions' }}</p><div class="project-links"><AssessmentLink data-testid="project-source" :project-id="project.id">View assessment ↗</AssessmentLink></div></div>
      <ElButton data-testid="project-browse" @click="emit('project', project)">Browse project</ElButton>
    </header>
    <span v-if="!answers.length" class="card-hole" aria-hidden="true"></span>
    <ResponseCard v-for="(answer, index) in answers" :key="`${answer.criterion}-${index}`" :row="answer" :query="conditions[index]?.text || ''" @project="emit('project', $event)" @criterion="emit('criterion', $event)" />
  </article>
</template>

<style scoped>
.project-card { position: relative; min-width: 0; background: var(--rr-surface); border-radius: var(--card-radius); box-shadow: var(--rr-shadow); padding-bottom: 0; }
.project-header { padding: var(--space-4) var(--card-inset) var(--space-6); display: flex; justify-content: space-between; align-items: flex-start; gap: var(--space-4); }
.project-header > div { min-width: 0; flex: 1; }
h2 { display: inline; margin: 0 var(--space-4) 0 0; font: var(--type-label); overflow-wrap: anywhere; }
.project-number { font: var(--type-control); color: var(--rr-muted); white-space: nowrap; }
p { margin: var(--space-2) 0 0; font: var(--type-heading); }
.project-links { display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); margin-top: var(--space-2); padding-top: var(--space-2); border-top: 2px solid var(--rr-rule); font: var(--type-control); }
.project-card :deep(.response-card) { box-shadow: none; border-radius: 0; border-top: 1px solid var(--rr-line); }
.project-card :deep(.response-card:not(:last-child) .card-hole) { display: none; }
.card-hole { position: absolute; left: 50%; bottom: 10px; width: 14px; height: 14px; margin-left: -7px; border-radius: 50%; background: var(--rr-ground); box-shadow: inset 0 1px 2px color-mix(in srgb, var(--rr-ink) 20%, transparent); }
@media (max-width: 600px) { .project-header { flex-wrap: wrap; } .project-header > div { flex-basis: 100%; } }
</style>
