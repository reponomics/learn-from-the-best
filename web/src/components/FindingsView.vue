<script setup lang="ts">
import { FINDING_TABLE_LIMITS } from '../finding-display'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import DataProvenance from './DataProvenance.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { cohortLabel, criterionLabel, rankingCsv, useFindings } from '../findings'
import type { FindingLevel, FindingMode, FindingRow } from '../findings-types'
import FindingEvidence from './FindingEvidence.vue'
import CriterionDetails from './CriterionDetails.vue'
import RequirementChart from './RequirementChart.vue'
import { useTableSort } from '../useTableSort'

const state = useFindings()
const { selection, result, rows, busy, error, selected, reason, sole, projects, evidenceBusy, evidenceError, evidenceTotal, hasMore } = state
const showAll = ref(false)
const { sort, direction, sortArrow, toggleSort, ariaSort, sortAction } = useTableSort<'projects' | 'sole_remaining'>('projects')
const evidence = ref<HTMLElement>()
let evidenceTrigger: HTMLElement | null = null
function compareRows(a: FindingRow, b: FindingRow) {
  return (direction.value === 'ascending' ? 1 : -1) * (a[sort.value] - b[sort.value]) || a.criterion.localeCompare(b.criterion)
}
const sorted = computed(() => [...rows.value].sort(compareRows))
const visibleRows = computed(() => showAll.value ? sorted.value : sorted.value.slice(0, FINDING_TABLE_LIMITS.requirements))
const levels: { value: FindingLevel; label: string }[] = [
  { value: 'passing', label: 'Passing' }, { value: 'silver', label: 'Silver' }, { value: 'gold', label: 'Gold' },
]
watch(result, () => { showAll.value = false })
function changeMode(mode: FindingMode) { state.selectCohort({ ...selection.value, mode, value: mode === 'remaining' ? 1 : 95 }) }
async function inspect(row: FindingRow, onlySole = false) {
  evidenceTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
  state.openEvidence(row, onlySole)
  await nextTick()
  evidence.value?.focus({ preventScroll: true })
  evidence.value?.scrollIntoView?.({ block: 'start', behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}
async function closeEvidence() {
  state.closeEvidence()
  await nextTick()
  if (evidenceTrigger?.isConnected) {
    evidenceTrigger.focus({ preventScroll: true })
    evidenceTrigger.scrollIntoView?.({ block: 'nearest' })
  }
}
function download() {
  if (!result.value) return
  const url = URL.createObjectURL(new Blob([rankingCsv({ ...result.value, ranking: [...result.value.ranking].sort(compareRows) })], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url; link.download = `remaining-requirements-${selection.value.level}-${selection.value.mode}-${selection.value.value}.csv`
  link.click(); URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="findings-view">
    <header class="findings-introduction finding-introduction">
      <div><h2>What remains before a badge?</h2><p>Compare the requirements still unsatisfied by projects close to their next Metal badge.</p></div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>

    <div class="findings-controls">
      <fieldset class="level-controls"><legend>Next badge</legend><div class="level-choices">
        <label v-for="level in levels" :key="level.value" :class="{ chosen: selection.level === level.value }"><input type="radio" name="finding-level" :value="level.value" :checked="selection.level === level.value" @change="state.selectCohort({ ...selection, level: level.value })">{{ level.label }}</label>
      </div></fieldset>
      <label class="mode-control">Compare by
        <select data-testid="findings-mode" :value="selection.mode" @change="changeMode(($event.target as HTMLSelectElement).value as FindingMode)">
          <option value="remaining">Conditions remaining</option><option value="percentage">Completion percentage</option>
        </select>
      </label>
      <label class="threshold-control">{{ selection.mode === 'remaining' ? 'How close?' : 'Completion band' }}
        <select data-testid="findings-threshold" v-if="selection.mode === 'remaining'" :value="selection.value" @change="state.selectCohort({ ...selection, value: Number(($event.target as HTMLSelectElement).value) })">
          <option :value="1">Exactly one</option><option :value="3">One to three</option><option :value="5">One to five</option>
        </select>
        <select data-testid="findings-threshold" v-else :value="selection.value" @change="state.selectCohort({ ...selection, value: Number(($event.target as HTMLSelectElement).value) })">
          <option :value="90">90–99%</option><option :value="95">95–99%</option><option :value="98">98–99%</option>
        </select>
      </label>
    </div>

    <p v-if="busy" class="findings-status" role="status">Reading the analysis…</p>
    <div v-if="error" class="message findings-error" role="alert">{{ error }} <button data-testid="findings-retry" type="button" @click="state.loadSummary">Retry findings</button></div>
    <template v-if="result">
      <div class="cohort-summary">
        <p><strong>{{ result.cohort.denominator.toLocaleString() }} {{ result.cohort.denominator === 1 ? 'project' : 'projects' }}</strong> with {{ cohortLabel(result.cohort) }}<span class="cohort-note">Prior badge levels are complete. Recorded scores have been checked against the scoring rules.</span></p>
        <button type="button" class="export-button" data-testid="findings-export" @click="download">Download table</button>
      </div>

      <div v-if="!result.cohort.denominator" class="findings-empty" data-testid="findings-empty">
        <h3>No projects in this cohort.</h3>
        <p v-if="selection.level === 'gold' && selection.mode === 'percentage' && selection.value === 98">Gold has {{ result.cohort.criteria_count }} conditions. One remaining condition gives a score of 96%, so the 98–99% band is empty.</p>
        <p v-else>Try allowing more remaining conditions or choosing another badge.</p>
        <button data-testid="findings-reset" type="button" @click="state.selectCohort({ ...selection, mode: 'remaining', value: 1 })">Compare exactly one remaining</button>
      </div>
      <template v-else>
        <RequirementChart :rows="sorted" :denominator="result.cohort.denominator" :sort="sort" :direction="direction" @sort="toggleSort" />
        <table class="findings-table" data-testid="findings-table">
          <caption>Remaining requirements for {{ levels.find(level => level.value === selection.level)?.label }}.<template v-if="FINDING_EVIDENCE_ENABLED"> Select a count to inspect the assessments.</template></caption>
          <thead><tr><th scope="col">Requirement</th><th data-testid="findings-sort-projects" scope="col" :aria-sort="ariaSort('projects')"><button data-testid="findings-sort-projects-button" type="button" :class="{ 'active-sort': sort === 'projects' }" :aria-label="sortAction('projects', 'projects')" @click="toggleSort('projects')">Projects<span v-if="sort === 'projects'" aria-hidden="true"> {{ sortArrow }}</span></button></th><th data-testid="findings-sort-sole" scope="col" :aria-sort="ariaSort('sole_remaining')"><button data-testid="findings-sort-sole-button" type="button" :class="{ 'active-sort': sort === 'sole_remaining' }" :aria-label="sortAction('sole_remaining', 'only condition')" @click="toggleSort('sole_remaining')">Only condition<span v-if="sort === 'sole_remaining'" aria-hidden="true"> {{ sortArrow }}</span></button></th></tr></thead>
          <tbody><tr data-testid="findings-row" v-for="row in visibleRows" :key="row.criterion" :class="{ 'selected-requirement': selected?.criterion === row.criterion }">
            <th scope="row"><button v-if="FINDING_EVIDENCE_ENABLED" type="button" class="requirement-name" data-testid="requirement-name" @click="inspect(row)">{{ criterionLabel(row.criterion) }}</button><span v-else class="requirement-name" data-testid="requirement-name">{{ criterionLabel(row.criterion) }}</span><CriterionDetails class="finding-wording" data-testid="findings-wording" :criterion="row.criterion" :level="selection.level" /></th>
            <td><button v-if="FINDING_EVIDENCE_ENABLED" type="button" class="count-link" data-testid="findings-inspect-projects" :aria-label="`Inspect ${row.projects} ${row.projects === 1 ? 'project' : 'projects'} for ${criterionLabel(row.criterion)}`" @click="inspect(row)">{{ row.projects.toLocaleString() }}</button><span v-else class="aggregate-count">{{ row.projects.toLocaleString() }}</span><span class="cohort-share">{{ row.percent_of_cohort?.toFixed(1) }}%</span><span class="share-bar" aria-hidden="true"><i :style="{ width: `${row.percent_of_cohort || 0}%` }" /></span></td>
            <td><button v-if="FINDING_EVIDENCE_ENABLED && row.sole_remaining" type="button" class="count-link sole-count" data-testid="findings-inspect-sole" :aria-label="`Inspect ${row.sole_remaining} ${row.sole_remaining === 1 ? 'project' : 'projects'} with only ${criterionLabel(row.criterion)} remaining`" @click="inspect(row, true)">{{ row.sole_remaining.toLocaleString() }}</button><span v-else :class="row.sole_remaining ? 'aggregate-count' : 'zero-count'">{{ row.sole_remaining.toLocaleString() }}</span></td>
          </tr></tbody>
        </table>
        <div v-if="rows.length > FINDING_TABLE_LIMITS.requirements" class="all-requirements"><button data-testid="findings-show-all" type="button" @click="showAll = !showAll">{{ showAll ? `Show first ${FINDING_TABLE_LIMITS.requirements}` : `Show all ${rows.length} requirements` }}</button></div>
        <p class="table-note">A project can have more than one remaining condition. “Only condition” counts projects with no other condition left at this level.</p>
      </template>

      <div v-if="FINDING_EVIDENCE_ENABLED && selected" ref="evidence" tabindex="-1"><FindingEvidence :row="selected" :level="selection.level" :projects="projects" :busy="evidenceBusy" :error="evidenceError" :total="evidenceTotal" :has-more="hasMore" :reason="reason" :sole="sole" @close="closeEvidence" @filter="state.filterEvidence" @more="state.more" @retry="state.retryEvidence" /></div>

      <AnimatedDisclosure class="findings-method" data-testid="findings-method" label="How to read this analysis">
        <p>Percentage bands cover different numbers of conditions at each badge level.</p>
        <dl><div><dt>Assessments in snapshot</dt><dd>{{ result.snapshot.projects.toLocaleString() }}</dd></div><div><dt>Candidate assessments in this band</dt><dd>{{ result.cohort.candidates.toLocaleString() }}</dd></div><div><dt>Excluded: incomplete prior level</dt><dd>{{ result.cohort.prerequisite_excluded.toLocaleString() }}</dd></div><div><dt>Excluded: score discrepancy</dt><dd>{{ result.cohort.score_mismatch_excluded.toLocaleString() }}</dd></div></dl>
      </AnimatedDisclosure>
    </template>
  </div>
</template>

<style scoped src="./finding-layout.css"></style>
<style scoped>
.findings-view { padding: var(--space-5) var(--space-5) var(--space-4); background: var(--rr-surface); box-shadow: var(--rr-shadow); border-radius: 0 0 4px 4px; }
.findings-introduction { margin-bottom: var(--space-5); }
.findings-introduction h2 { margin: 0 0 var(--space-2); font: var(--type-title); }
.findings-introduction p { margin: 0; max-width: 55ch; color: var(--rr-muted); }
.findings-controls { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: var(--space-4); padding: var(--space-4) 0 var(--space-5); border-top: 1px solid var(--rr-line); border-bottom: 1px solid var(--rr-line-strong); }
.findings-controls label, legend { font: var(--type-control); }
.mode-control, .threshold-control { display: flex; flex-direction: column; gap: var(--space-2); min-width: 0; }
.findings-controls select { width: 100%; padding: var(--space-2); height: 41px; }
fieldset { min-width: 0; margin: 0; padding: 0; border: 0; }
legend { padding: 0; margin-bottom: var(--space-2); }
.level-choices { display: flex; min-height: 41px; border: 1px solid var(--rr-line-strong); border-radius: 2px; }
.level-choices label { position: relative; display: flex; flex: 1; justify-content: center; align-items: center; cursor: pointer; padding: var(--space-1); }
.level-choices label + label { border-left: 1px solid var(--rr-line); }
.level-choices .chosen { background: var(--rr-sunk); color: var(--rr-accent); box-shadow: inset 0 -2px var(--rr-accent); }
.level-choices input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.level-choices label:focus-within { outline: 2px solid #1d4f91; outline-offset: 3px; z-index: 1; }
.cohort-summary { display: flex; align-items: start; justify-content: space-between; gap: var(--space-5); margin: var(--space-5) 0 var(--space-4); }
.cohort-summary p { margin: 0; }
.cohort-summary strong { font-weight: var(--weight-strong); }
.cohort-note { display: block; color: var(--rr-muted); font: var(--type-helper); margin-top: var(--space-1); }
.export-button { flex-shrink: 0; font: var(--type-caption); padding: var(--space-1) var(--space-2); }
.findings-table { width: 100%; border-collapse: collapse; table-layout: fixed; }
caption { text-align: left; font: var(--type-helper); color: var(--rr-muted); padding-bottom: var(--space-3); }
th, td { text-align: left; vertical-align: top; }
thead th { font: var(--type-caption); border-bottom: 2px solid var(--rr-rule); padding: var(--space-2) var(--space-3); }
thead th:first-child { width: 58%; }
thead th:nth-child(2) { width: 21%; }
thead th:last-child { width: 21%; }
thead button { border: 0; background: none; font: inherit; padding: 0; text-align: left; }
thead .active-sort { text-decoration: underline; text-underline-offset: 3px; }
tbody th, tbody td { border-bottom: 1px solid var(--rr-line); padding: var(--space-4) var(--space-3); }
tbody th { font-weight: var(--weight-regular); }
.requirement-name { border: 0; background: none; padding: 0; text-align: left; font: var(--type-body); font-weight: var(--weight-strong); line-height: 1.4; }
button.requirement-name:hover { color: var(--rr-accent); text-decoration: underline; }
.count-link { border: 0; background: none; padding: 0; font: var(--type-label); color: var(--rr-accent); text-decoration: underline; text-underline-offset: 3px; }
.aggregate-count { font: var(--type-label); }
.cohort-share { display: block; font: var(--type-caption); color: var(--rr-muted); margin: var(--space-1) 0; }
.share-bar { display: block; width: 80%; height: 4px; background: var(--rr-line); }
.share-bar i { display: block; height: 100%; background: var(--rr-accent); }
.zero-count { font: var(--type-control); color: var(--rr-muted); }
.selected-requirement { background: var(--rr-sunk); }
.table-note { color: var(--rr-muted); font: var(--type-helper); margin: var(--space-3) 0 0; max-width: 72ch; }
.all-requirements { margin: var(--space-4) 0; text-align: center; }
.all-requirements button { font: var(--type-caption); }
.findings-status, .findings-error { margin: var(--space-5) 0; }
.findings-empty { padding: var(--space-4) 0 var(--space-5); }
.findings-empty h3 { margin: 0 0 var(--space-2); font: var(--type-heading); }
.findings-empty p { margin: 0 0 var(--space-4); max-width: 60ch; }
.findings-method { margin-top: var(--space-5); border-top: 1px solid var(--rr-line); padding-top: var(--space-4); color: var(--rr-muted); }
.findings-method :deep(summary) { cursor: pointer; font: var(--type-control); color: var(--rr-ink); }
.findings-method p { margin: var(--space-3) 0; max-width: 75ch; }
.findings-method dl { margin: var(--space-4) 0; }
.findings-method dl > div { display: flex; gap: var(--space-4); justify-content: space-between; max-width: 600px; border-bottom: 1px solid var(--rr-line); padding: var(--space-1) 0; }
.findings-method dd { margin: 0; font: var(--type-control); }
@media (max-width: 760px) {
  .findings-controls { grid-template-columns: 1fr 1fr; }
  .level-controls { grid-column: 1 / -1; }
  .level-choices { max-width: 300px; }
}
@media (max-width: 480px) {
  .findings-view { padding: var(--space-4); }
  .findings-controls { grid-template-columns: 1fr; gap: var(--space-3); }
  .level-choices { max-width: none; }
  .cohort-summary { flex-direction: column; gap: var(--space-3); }
  thead th:first-child { width: 52%; }
  thead th:nth-child(2) { width: 24%; }
  thead th:last-child { width: 24%; }
  thead th, tbody th, tbody td { padding-inline: var(--space-2); }
  thead th { font-size: .8125rem; }
}
</style>
