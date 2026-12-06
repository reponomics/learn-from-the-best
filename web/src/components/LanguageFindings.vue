<script setup lang="ts">
import './finding-layout.css'
import { ElButton, ElInput } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import { FINDING_TABLE_LIMITS } from '../finding-display'
import DataProvenance from './DataProvenance.vue'
import LanguageChart from './LanguageChart.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { languageCsv, languageLevels, languageRows, useLanguageFindings } from '../language-findings'
import type { FindingLevel } from '../findings-types'
import type { LanguageSelection } from '../language-findings-types'
import LanguageEvidence from './LanguageEvidence.vue'
import { useTableSort } from '../useTableSort'

const state = useLanguageFindings()
const { grouping, result, busy, error, selected, projects, evidenceBusy, evidenceError, evidenceTotal, hasMore } = state
const goldOnly = ref(true), query = ref(''), showAll = ref(false)
const { sort, direction, sortArrow, toggleSort, ariaSort, sortAction } = useTableSort<FindingLevel>('gold')
const rows = computed(() => languageRows(result.value?.languages || [], goldOnly.value, query.value, sort.value, direction.value))
const visible = computed(() => showAll.value ? rows.value : rows.value.slice(0, FINDING_TABLE_LIMITS.languages))
const evidence = ref<HTMLElement>()
let evidenceTrigger: HTMLElement | null = null
watch([result, goldOnly, query, sort, direction], () => { showAll.value = false })
async function inspect(value: LanguageSelection) {
  evidenceTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
  state.openEvidence(value)
  await nextTick()
  evidence.value?.focus({ preventScroll: true })
  evidence.value?.scrollIntoView?.({ block: 'start', behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}
async function closeEvidence() {
  state.closeEvidence(); await nextTick()
  if (evidenceTrigger?.isConnected) {
    evidenceTrigger.focus({ preventScroll: true })
    evidenceTrigger.scrollIntoView?.({ block: 'nearest' })
  }
}
function download() {
  if (!result.value) return
  const url = URL.createObjectURL(new Blob([languageCsv(result.value, rows.value)], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url; link.download = `languages-${grouping.value}-${goldOnly.value ? 'gold-labels' : 'all-labels'}.csv`
  link.click(); URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="language-findings">
    <header class="language-introduction finding-introduction">
      <div><h2>Which languages appear among badge holders?</h2><p>Explore the languages recorded by Gold projects and compare their rankings across Metal badge levels.</p></div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>

    <div class="language-controls">
      <label>Group projects by<FindingSelect v-model="grouping" class="grouping-control" data-testid="grouping-control" id="grouping-control" label="Group projects by" :options="[{ value: 'highest', label: 'Highest badge held' }, { value: 'cumulative', label: 'At least this badge' }]" /></label>
      <label>Languages to compare<FindingSelect v-model="goldOnly" class="language-scope" data-testid="language-scope" id="language-scope" label="Languages to compare" :options="[{ value: true, label: 'Represented in Gold' }, { value: false, label: 'All badge holders' }]" /></label>
      <label>Find a language<ElInput aria-label="Find a language" v-model="query" type="search" placeholder="e.g. Python" class="language-query" data-testid="language-query" /></label>
    </div>

    <p v-if="busy" class="language-status" role="status">Reading the language analysis…</p>
    <div v-if="error" role="alert" class="message language-status">{{ error }} <ElButton data-testid="language-retry" native-type="button" @click="state.loadSummary">Retry language analysis</ElButton></div>
    <template v-if="result">
      <div class="language-summary"><p><strong>{{ result.cohorts.gold.projects.toLocaleString() }} Gold projects</strong>, of which {{ result.cohorts.gold.reported.toLocaleString() }} have a language entry.<span>{{ result.cohorts.gold.labels }} distinct recorded labels, including build formats and annotated names.</span></p><ElButton native-type="button" class="export-languages" data-testid="export-languages" :disabled="!rows.length" @click="download">Download table</ElButton></div>
      <LanguageChart v-if="rows.length" :rows="rows" :cohorts="result.cohorts" :grouping="grouping" :sort="sort" :direction="direction" @sort="toggleSort" />
      <p class="grouping-note" data-testid="grouping-note">{{ grouping === 'highest' ? 'Each project appears in one badge group: its highest recorded badge.' : 'Badge groups overlap: Silver and Gold projects also count toward Passing; Gold projects also count toward Silver.' }}</p>
      <p class="table-guide">Each cell shows projects, share of the badge group, and rank. Select a badge heading to rank by that group; select a count to inspect its assessments.</p>

      <table v-if="rows.length" class="language-table" data-testid="language-table">
        <caption>{{ goldOnly ? 'Labels represented in Gold' : 'Labels across all badge holders' }}<span v-if="query.trim()"> matching “{{ query.trim() }}”</span>. {{ rows.length }} {{ rows.length === 1 ? 'label' : 'labels' }}<span v-if="visible.length < rows.length">; showing the first {{ visible.length }}</span>.</caption>
        <thead><tr><th scope="col">Language</th><th v-for="level in languageLevels" :key="level.value" :data-testid="`language-sort-${level.value}`" scope="col" :aria-sort="ariaSort(level.value)"><ElButton native-type="button" :class="{ 'active-sort': sort === level.value }" :aria-label="sortAction(level.value, `${level.label} projects`)" @click="toggleSort(level.value)">{{ level.label }}<span v-if="sort === level.value" aria-hidden="true"> {{ sortArrow }}</span></ElButton><span class="cohort-size">{{ result.cohorts[level.value].projects.toLocaleString() }} projects</span></th></tr></thead>
        <tbody><tr data-testid="language-row" v-for="row in visible" :key="row.id" :class="{ 'selected-language': selected?.id === row.id }">
          <th data-testid="language-label" scope="row">{{ row.label }}</th>
          <td v-for="level in languageLevels" :key="level.value" :data-testid="`language-cell-${level.value}`">
            <ElButton link v-if="row.levels[level.value].projects" native-type="button" class="language-count" :data-testid="`language-inspect-${row.id}-${level.value}`" :aria-label="`Inspect ${row.levels[level.value].projects} ${level.label} projects reporting ${row.label}`" @click="inspect({ id: row.id, label: row.label, level: level.value })">{{ row.levels[level.value].projects.toLocaleString() }}</ElButton><span v-else class="zero-count">0</span>
            <span class="language-share" data-testid="language-share">{{ row.levels[level.value].percent === null ? '—' : `${row.levels[level.value].percent?.toFixed(1)}%` }}</span>
            <span class="share-bar" aria-hidden="true"><i :style="{ width: `${row.levels[level.value].percent || 0}%` }" /></span>
            <span class="language-rank">{{ row.levels[level.value].rank === null ? 'Unranked' : `Rank ${row.levels[level.value].rank}` }}</span>
          </td>
        </tr></tbody>
      </table>
      <div v-else class="language-empty" data-testid="language-empty"><h3>No language labels match.</h3><p>Try another spelling or include languages from all badge holders.</p><ElButton native-type="button" @click="query = ''; goldOnly = false">Show all badge-holder languages</ElButton></div>
      <div v-if="rows.length > FINDING_TABLE_LIMITS.languages" class="all-languages"><ElButton data-testid="language-show-all" native-type="button" @click="showAll = !showAll">{{ showAll ? `Show first ${FINDING_TABLE_LIMITS.languages}` : `Show all ${rows.length} labels` }}</ElButton></div>
      <p class="table-note" data-testid="table-note">A project counts once for each language it lists. Shares use every project in the badge group, including missing language entries, and can sum to more than 100%. Equal counts share a rank; ranks cover all labels, even when this table is filtered.</p>

      <div v-if="selected" ref="evidence" tabindex="-1"><LanguageEvidence :selected="selected" :grouping="grouping" :projects="projects" :busy="evidenceBusy" :error="evidenceError" :total="evidenceTotal" :has-more="hasMore" @close="closeEvidence" @more="state.more" @retry="state.retryEvidence" /></div>

      <AnimatedDisclosure class="language-method" data-testid="language-method" label="How to read this analysis">
        <p>Language entries are free text. Comma-separated labels are counted once per project, with case differences and a small set of aliases combined (for example, JS and JavaScript). “CII estimate” annotations are retained in the evidence but removed from language labels. Other qualifiers, combined names, punctuation, and unfamiliar labels remain as recorded.</p>
        <p>Labels include build files and formats such as Dockerfile and Makefile. “C/C++”, “Java (backend)”, and “-(None)” remain separate labels; they are not silently reinterpreted as individual languages or missing data. Blank entries are unknown; a lone “-” means no implementation language.</p>
        <table class="coverage-table" data-testid="coverage-table"><caption>Language-entry coverage. Select a missing-data count to inspect those assessments.</caption><thead><tr><th scope="col">Badge</th><th scope="col">Reported</th><th scope="col">Unknown</th><th scope="col">None</th></tr></thead><tbody><tr v-for="level in languageLevels" :key="level.value"><th scope="row">{{ level.label }}</th><td>{{ result.cohorts[level.value].reported.toLocaleString() }}</td><td><ElButton link :data-testid="`language-unknown-${level.value}`" v-if="result.cohorts[level.value].unknown" native-type="button" :aria-label="`Inspect ${result.cohorts[level.value].unknown} ${level.label} projects with unknown language`" @click="inspect({ id: '@unknown', label: 'Unknown language', level: level.value })">{{ result.cohorts[level.value].unknown.toLocaleString() }}</ElButton><span v-else>0</span></td><td><ElButton link :data-testid="`language-none-${level.value}`" v-if="result.cohorts[level.value].none" native-type="button" :aria-label="`Inspect ${result.cohorts[level.value].none} ${level.label} projects reporting no implementation language`" @click="inspect({ id: '@none', label: 'No implementation language', level: level.value })">{{ result.cohorts[level.value].none.toLocaleString() }}</ElButton><span v-else>0</span></td></tr></tbody></table>
        <p>Badge groups use the recorded Metal tier. In-progress assessments are excluded.</p>
        <p class="source-count">{{ result.snapshot.projects.toLocaleString() }} assessments in the source export.</p>
      </AnimatedDisclosure>
    </template>
  </div>
</template>

<style scoped>
.language-findings { padding: var(--space-5) var(--space-5) var(--space-4); background: var(--rr-surface); box-shadow: var(--rr-shadow); border-radius: 0 0 4px 4px; }
.language-introduction { margin-bottom: var(--space-5); }
h2 { margin: 0 0 var(--space-2); font: var(--type-title); }
.language-introduction p { margin: 0; max-width: 55ch; color: var(--rr-muted); }
.language-controls { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: var(--space-4); padding: var(--space-4) 0 var(--space-5); border-top: 1px solid var(--rr-line); border-bottom: 1px solid var(--rr-line-strong); }
.language-controls label { display: flex; flex-direction: column; gap: var(--space-2); font: var(--type-control); min-width: 0; }
.language-summary { display: flex; align-items: start; justify-content: space-between; gap: var(--space-4); margin-top: var(--space-5); }
.language-summary p { margin: 0; }
.language-summary span { display: block; color: var(--rr-muted); }
.export-languages { flex-shrink: 0; font: var(--type-caption); padding: var(--space-1) var(--space-2); }
.grouping-note { margin: var(--space-3) 0 var(--space-2); }
.table-guide, .table-note { color: var(--rr-muted); font: var(--type-helper); }
.table-guide { margin: var(--space-2) 0 var(--space-4); }
table { width: 100%; table-layout: fixed; border-collapse: collapse; }
caption { text-align: left; font: var(--type-helper); color: var(--rr-muted); padding-bottom: var(--space-3); }
th, td { text-align: left; vertical-align: top; }
.language-table thead th { width: 22%; font: var(--type-caption); border-bottom: 2px solid var(--rr-rule); padding: var(--space-2) var(--space-3); }
.language-table thead th:first-child { width: 34%; }
thead button { border: 0; background: none; font: inherit; padding: 0; text-align: left; }
.active-sort { text-decoration: underline; text-underline-offset: 3px; }
.cohort-size { display: block; color: var(--rr-muted); margin-top: var(--space-1); }
.language-table tbody th, .language-table tbody td { border-bottom: 1px solid var(--rr-line); padding: var(--space-3); }
.language-table tbody th { font-weight: var(--weight-strong); overflow-wrap: anywhere; }
.language-count { border: 0; background: none; padding: 0; color: var(--rr-accent); font: var(--type-label); text-decoration: underline; text-underline-offset: 3px; }
.language-share, .language-rank { display: block; font: var(--type-caption); color: var(--rr-muted); }
.language-share { margin-top: var(--space-half); }
.language-rank { margin-top: var(--space-1); }
.share-bar { display: block; height: 3px; width: 80%; background: var(--rr-line); margin: var(--space-1) 0; }
.share-bar i { display: block; height: 100%; background: var(--rr-accent); }
.zero-count { font: var(--type-control); color: var(--rr-muted); }
.selected-language { background: var(--rr-sunk); }
.all-languages { margin: var(--space-4) 0; text-align: center; }
.all-languages button { font: var(--type-caption); }
.language-status { margin: var(--space-5) 0; }
.language-empty { padding: var(--space-4) 0; }
.language-empty h3 { margin: 0; font: var(--type-heading); }
.language-method { margin-top: var(--space-5); padding-top: var(--space-4); border-top: 1px solid var(--rr-line); color: var(--rr-muted); }
.language-method :deep(summary) { cursor: pointer; color: var(--rr-ink); font: var(--type-control); }
.language-method p { margin: var(--space-3) 0; max-width: 75ch; }
.coverage-table { margin: var(--space-4) 0; font: var(--type-caption); }
.coverage-table th, .coverage-table td { padding: var(--space-2) var(--space-3); border-bottom: 1px solid var(--rr-line); }
.coverage-table button { border: 0; background: none; padding: 0; font: inherit; color: var(--rr-accent); text-decoration: underline; }
.source-count { font: var(--type-caption); }
@media (max-width: 700px) { .language-controls { grid-template-columns: 1fr 1fr; } .language-controls label:last-child { grid-column: 1 / -1; } }
@media (max-width: 500px) { .language-findings { padding: var(--space-4); } .language-controls { grid-template-columns: 1fr; } .language-summary { flex-wrap: wrap; } .language-table thead th, .language-table tbody th, .language-table tbody td { padding-inline: var(--space-2); } .language-table tbody th { font-size: 1rem; } .language-table thead th, .language-share, .language-rank, .cohort-size { font-size: .75rem; line-height: 1.125rem; } .cohort-size { max-width: 8ch; } .coverage-table { font-size: .75rem; } }
</style>
