<script setup lang="ts">
import './finding-layout.css'
import { computed, ref, watch } from 'vue'
import { ElButton } from 'element-plus'
import { languageLevels, useLanguageFindings } from '../language-findings'
import { leadingLanguages } from '../language-story'
import type { LanguageResponseSelection } from '../language-response-selection'
import { languageResponseSearchHash } from '../finding-response-search'
import { projectRepositoryUrl } from '../project-links'
import DataProvenance from './DataProvenance.vue'
import FindingSelect from './FindingSelect.vue'
import FindingShareRows from './FindingShareRows.vue'

const emit = defineEmits<{ 'language-responses': [LanguageResponseSelection] }>()
const { result, busy, error, loadSummary } = useLanguageFindings()
const selectedId = ref('shell')
const options = computed(() => [...(result.value?.languages ?? [])]
  .sort((a, b) => a.label.localeCompare(b.label))
  .map(row => ({ value: row.id, label: row.label })))
const selected = computed(() => result.value?.languages.find(row => row.id === selectedId.value))
const rankings = computed(() => languageLevels.map(level => ({
  ...level, total: result.value?.cohorts[level.value].projects ?? 0,
  rows: leadingLanguages(result.value?.languages ?? [], level.value).map(row => ({
    id: row.id, label: row.label, count: row.levels[level.value].projects, total: result.value!.cohorts[level.value].projects,
  })),
})))
const comparisons = computed(() => result.value && selected.value ? languageLevels.map(level => {
  const total = result.value!.cohorts[level.value].projects
  const count = selected.value!.levels[level.value].projects
  return { ...level, count, total, share: total ? count / total * 100 : null,
    selection: { language: { id: selected.value!.id, label: selected.value!.label }, level: level.value } }
}) : [])
watch(result, value => {
  if (value && !value.languages.some(row => row.id === selectedId.value)) {
    selectedId.value = leadingLanguages(value.languages, 'passing')[0]?.id ?? value.languages[0]?.id ?? ''
  }
})
</script>

<template>
  <article class="language-story" data-testid="language-story">
    <header class="finding-introduction">
      <div>
        <p class="story-kicker">04 / Ecosystem</p>
        <h2>Languages across badge levels</h2>
        <p class="story-deck">Which languages appear most often among Passing, Silver, and Gold badge holders?</p>
      </div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>

    <p v-if="busy" role="status">Reading the language counts…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton data-testid="language-retry" @click="loadSummary">Retry finding</ElButton></div>
    <template v-if="result">
      <section aria-labelledby="language-rankings-title">
        <header class="study-section-heading">
          <h3 id="language-rankings-title">Most common entries</h3>
        </header>
        <p class="language-context">Projects are grouped by their highest Metal badge: Passing, Silver, or Gold. Each percentage is the share of all projects in that group, including those with no language entry.</p>
        <div class="language-rankings">
          <figure v-for="group in rankings" :key="group.value" class="language-ranking" :data-testid="`${group.value}-languages`">
            <figcaption><h4>{{ group.label }}</h4><span>{{ group.total.toLocaleString() }} projects</span></figcaption>
            <FindingShareRows v-if="group.rows.length && group.total" :rows="group.rows" />
            <p v-else data-testid="language-empty">{{ group.total ? 'No recorded languages in this group.' : 'No projects in this group.' }}</p>
          </figure>
        </div>
        <p class="language-context">Projects can list more than one language, so shares need not add up to 100%. These recorded entries also include build formats and other labels.</p>
      </section>

      <section v-if="options.length" class="language-comparison" aria-labelledby="language-comparison-title">
        <div class="comparison-heading">
          <h3 id="language-comparison-title">Compare a language</h3>
          <div class="language-picker"><label for="story-language">Language</label><FindingSelect id="story-language" data-testid="story-language" v-model="selectedId" :options="options" label="Compare a language" filterable /></div>
        </div>
        <ul class="badge-comparison" data-testid="language-badges" :aria-label="`${selected?.label} by highest badge`">
          <li v-for="group in comparisons" :key="group.value" :data-testid="`language-badge-${group.value}`">
            <h4>{{ group.label }}</h4>
            <div class="badge-values"><strong>{{ group.share === null ? '—' : `${group.share.toFixed(1)}%` }}</strong><span>{{ group.count.toLocaleString() }} of {{ group.total.toLocaleString() }}</span></div>
            <span class="study-chart-track" aria-hidden="true"><i v-if="group.share !== null" :style="{ width: `${group.share}%` }" /></span>
            <a v-if="group.count && group.total" :href="languageResponseSearchHash(group.selection)" :aria-label="`Explore ${group.label} responses for ${selected?.label}`" @click.exact.prevent="emit('language-responses', group.selection)">Explore responses →</a>
            <span v-else class="empty-group">{{ group.total ? 'No projects list this entry' : 'No projects in this group' }}</span>
          </li>
        </ul>
      </section>
      <p class="method-link"><a :href="`${projectRepositoryUrl}/blob/main/findings/languages/README.md`" target="_blank" rel="noopener noreferrer">Methodology ↗</a></p>
    </template>
  </article>
</template>

<style scoped>
.language-story { padding: var(--space-6); }
.story-kicker { margin: 0 0 var(--space-3); color: var(--rr-muted); font: 600 .6875rem/1.5 var(--font-control); text-transform: uppercase; letter-spacing: .09em; }
h2 { margin: 0 0 var(--space-3); font: 400 clamp(2.5rem, 5vw, 3.5rem)/1.05 var(--font-serif); }
.story-deck { margin: 0; max-width: 55ch; font: var(--type-intro); color: var(--rr-muted); }
h3 { margin: 0; font: var(--type-title); }
.language-rankings { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-5); }
.language-ranking { min-width: 0; margin: 0; padding: var(--space-4); background: var(--rr-blue-50); border-top: 2px solid var(--rr-line-strong); }
.language-ranking figcaption { display: flex; align-items: baseline; flex-wrap: wrap; gap: var(--space-1) var(--space-3); padding-bottom: var(--space-4); margin-bottom: var(--space-4); border-bottom: 1px solid var(--rr-line); }
.language-ranking figcaption > span { color: var(--rr-muted); font: var(--type-control); }
.language-context { max-width: 75ch; margin: var(--space-4) 0; font: var(--type-body); }
.language-comparison { margin-top: var(--space-6); padding-top: var(--space-5); border-top: 1px solid var(--rr-line); }
.comparison-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: var(--space-4); }
.language-picker { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); min-width: 0; }
.language-picker label { font: var(--type-control); }
.language-picker .finding-select { width: 14rem; max-width: 100%; }
.badge-comparison { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); list-style: none; padding: 0; margin: var(--space-5) 0 0; gap: var(--space-5); }
.badge-comparison li { display: grid; grid-template-rows: auto auto auto 1fr; gap: var(--space-3); min-width: 0; }
h4 { font: 400 1.5rem/1.2 var(--font-serif); margin: 0; }
.badge-values { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: var(--space-1) var(--space-3); font-variant-numeric: tabular-nums; }
.badge-values strong { color: var(--rr-blue-800); font: 600 1.25rem/1.5 var(--font-control); }
.badge-values span { color: var(--rr-muted); font: var(--type-control); }
.badge-comparison a, .empty-group { font: var(--type-control); align-self: end; }
.empty-group { color: var(--rr-muted); }
.method-link { margin: var(--space-5) 0 0; font: var(--type-control); }
@media (max-width: 850px) { .language-rankings { gap: var(--space-3); } .language-ranking { padding: var(--space-3); } }
@media (max-width: 680px) {
  .language-rankings { grid-template-columns: minmax(0, 1fr); gap: var(--space-4); }
  .badge-comparison { grid-template-columns: 1fr; gap: var(--space-5); }
  .badge-comparison li { grid-template-columns: auto 1fr; grid-template-rows: auto auto auto; gap: var(--space-2) var(--space-4); }
  .badge-values { display: grid; justify-content: stretch; justify-items: end; gap: 0; }
  .badge-comparison .study-chart-track, .badge-comparison a, .empty-group { grid-column: 1 / -1; }
  .language-picker { width: 100%; }
  .language-picker .finding-select { flex: 1; width: auto; min-width: 9rem; }
}
@media (max-width: 480px) { .language-story { padding: var(--space-4); } }
</style>
