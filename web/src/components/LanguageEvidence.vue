<script setup lang="ts">
import { ElButton } from 'element-plus'
import AssessmentLink from './AssessmentLink.vue'
import { languageLevels } from '../language-findings'
import type { LanguageGrouping, LanguageProject, LanguageSelection } from '../language-findings-types'
defineProps<{
  selected: LanguageSelection; grouping: LanguageGrouping; projects: LanguageProject[];
  busy: boolean; error: string; total: number; hasMore: boolean;
}>()
const emit = defineEmits<{ close: []; more: []; retry: [] }>()
</script>

<template>
  <section class="language-evidence" data-testid="language-evidence" aria-labelledby="language-evidence-heading" :aria-busy="busy">
    <header class="evidence-heading">
      <div><h3 id="language-evidence-heading">{{ selected.label }}</h3><p>{{ grouping === 'highest' ? 'Highest badge: ' : 'At least ' }}{{ languageLevels.find(level => level.value === selected.level)?.label }}.</p></div>
      <ElButton native-type="button" class="close-evidence" data-testid="close-evidence" @click="emit('close')">Close evidence</ElButton>
    </header>
    <p v-if="busy && !projects.length" role="status">Opening the assessments…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton native-type="button" data-testid="language-evidence-retry" @click="emit('retry')">Retry evidence</ElButton></div>
    <p v-if="!busy && !error" class="evidence-status" data-testid="evidence-status" role="status">{{ total.toLocaleString() }} {{ total === 1 ? 'assessment' : 'assessments' }}<span v-if="total > projects.length">; showing {{ projects.length.toLocaleString() }}</span></p>
    <p v-if="!busy && !error && !projects.length">No assessments match this language and badge group.</p>
    <ol class="evidence-list">
      <li v-for="project in projects" :key="project.id" class="evidence-entry" data-testid="evidence-entry">
        <header><h4><AssessmentLink :project-id="project.id">{{ project.name || `Project ${project.id}` }}</AssessmentLink></h4><span class="project-reference">No. {{ project.id }}</span></header>
        <p class="entry-label">Recorded implementation languages</p>
        <p class="raw-language" data-testid="raw-language">{{ project.raw?.trim() ? project.raw : 'No language entry provided.' }}</p>
        <p v-if="project.annotations.length" class="annotation-note" data-testid="annotation-note">Recorded annotation: {{ project.annotations.join(', ') }}</p>
        <AssessmentLink :project-id="project.id" class="assessment-link" data-testid="assessment-link">View assessment ↗</AssessmentLink>
      </li>
    </ol>
    <div v-if="hasMore" class="evidence-more"><ElButton native-type="button" :disabled="busy" data-testid="language-evidence-more" @click="emit('more')">{{ busy ? 'Loading assessments…' : 'Load more assessments' }}</ElButton></div>
  </section>
</template>

<style scoped>
.language-evidence { margin-top: var(--space-6); padding-top: var(--space-5); border-top: 3px solid var(--rr-rule); scroll-margin-top: var(--space-4); }
.evidence-heading { display: flex; justify-content: space-between; align-items: start; gap: var(--space-4); }
h3 { margin: 0; font: var(--type-title); overflow-wrap: anywhere; }
.evidence-heading p { margin: var(--space-1) 0 var(--space-4); color: var(--rr-muted); }
.close-evidence { flex-shrink: 0; padding: var(--space-1) var(--space-2); font: var(--type-caption); }
.evidence-status { color: var(--rr-muted); }
.evidence-list { list-style: none; margin: 0; padding: 0; }
.evidence-entry { border-bottom: 1px solid var(--rr-line); padding: var(--space-4) 0; }
.evidence-entry header { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2) var(--space-4); }
h4 { margin: 0; font: var(--type-label); overflow-wrap: anywhere; }
h4 a { color: var(--rr-ink); }
.project-reference, .entry-label, .annotation-note, .assessment-link { font: var(--type-caption); }
.project-reference, .entry-label, .annotation-note { color: var(--rr-muted); }
.entry-label { margin: var(--space-3) 0 var(--space-1); }
.raw-language { white-space: pre-wrap; overflow-wrap: anywhere; margin: var(--space-1) 0; }
.evidence-more { text-align: center; margin-top: var(--space-5); }
@media (max-width: 600px) { .evidence-heading { flex-wrap: wrap; margin-bottom: var(--space-3); } .evidence-heading p { margin-bottom: 0; } }
</style>
