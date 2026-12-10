<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import './finding-layout.css'
import { ElButton, ElSegmented } from 'element-plus'
import { computed, ref, watch } from 'vue'
import FindingSelect from './FindingSelect.vue'
import CriterionRules from './CriterionRules.vue'
import { criterionId, criterionLabel, rankingCsv, useFindings } from '../findings'
import type { HurdleLevel, HurdleStudy, FindingRow, FindingsResult } from '../findings-types'
import type { Selection } from '../types'
import { requirementResponseSearch } from '../finding-response-search'
import { sharedSearchHash } from '../search-sharing'
import { requirementSeries } from '../requirement-series'
import { useTableSort } from '../useTableSort'

const props = withDefaults(defineProps<{ snapshot?: FindingsResult['snapshot']; study?: HurdleStudy }>(), { study: 'requirements' })
const emit = defineEmits<{ responses: [Selection] }>()
const state = useFindings(props.snapshot, props.study)
const { selection, result, busy, error } = state
const expanded = ref<string | null>(null)
const resultsRegion = ref<HTMLElement>()
const pendingHeight = ref(0)
const { sort, direction, sortArrow, toggleSort, ariaSort, sortAction } = useTableSort<'projects' | 'sole_remaining'>('projects')
const levels = requirementSeries[props.study].levels
const elementId = (name: string) => `${props.study}-${name}`
function compareRows(a: FindingRow, b: FindingRow) {
  return (direction.value === 'ascending' ? 1 : -1) * (a[sort.value] - b[sort.value]) || a.criterion.localeCompare(b.criterion)
}
const sorted = computed(() => [...(result.value?.ranking ?? [])].sort(compareRows))
const groupLabel = computed(() => selection.value.value === 1 ? '1 left' : `1–${selection.value.value} left`)
const columns = computed(() => selection.value.value === 1 ? 2 : 3)
watch(busy, loading => {
  // Measure before Vue removes the previous table so changing filters keeps its place.
  if (loading) pendingHeight.value = resultsRegion.value?.getBoundingClientRect().height ?? 0
})
watch(result, () => { expanded.value = null })
watch(() => selection.value.value, value => { if (value === 1) sort.value = 'projects' })
function countsFor(row: FindingRow) {
  const denominator = result.value?.cohort.denominator ?? 0
  const fields = selection.value.value === 1 ? ['projects'] as const : ['projects', 'sole_remaining'] as const
  return fields.map(field => ({
    field, count: row[field],
    share: denominator > 0 && row.percent_of_cohort !== null ? row[field] / denominator * 100 : null,
  }))
}
function searchFor(row: FindingRow): Selection | null {
  return result.value?.cohort.criteria_count ? requirementResponseSearch(result.value.cohort, row.criterion) : null
}
function download() {
  if (!result.value) return
  const url = URL.createObjectURL(new Blob([rankingCsv({ ...result.value, ranking: sorted.value })], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url; link.download = `remaining-requirements-${selection.value.level}-${selection.value.value}.csv`
  link.click(); URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="requirement-explorer">
    <header class="explorer-heading"><h3>Explore the data</h3><ElButton :disabled="!result" text data-testid="findings-export" @click="download">Download CSV ↓</ElButton></header>
    <div class="findings-controls">
      <fieldset><legend>Next badge</legend>
        <ElSegmented class="level-choices" aria-label="Next badge" :model-value="selection.level" :options="levels" @update:model-value="state.selectCohort({ ...selection, level: $event as HurdleLevel })" />
      </fieldset>
      <label class="threshold-control">Requirements left
        <FindingSelect data-testid="findings-threshold" :model-value="selection.value" @update:model-value="state.selectCohort({ ...selection, value: Number($event) })" :id="elementId('findings-threshold')" label="Requirements left" :options="[{ value: 1, label: 'Exactly one' }, { value: 3, label: 'One to three' }, { value: 5, label: 'One to five' }]" />
      </label>
    </div>
    <div ref="resultsRegion" class="explorer-results" :style="{ minHeight: busy || error ? `${pendingHeight}px` : undefined }">
      <p v-if="busy" class="findings-status" role="status">Loading the table…</p>
      <div v-if="error" class="message" role="alert">{{ error }} <ElButton data-testid="findings-retry" @click="state.loadSummary">Retry table</ElButton></div>
      <div :aria-busy="busy">
        <template v-if="result">
          <p class="cohort-summary" data-testid="cohort-summary">{{ result.cohort.denominator.toLocaleString() }} {{ result.cohort.denominator === 1 ? 'project' : 'projects' }} · {{ groupLabel }} · {{ sorted.length }} criteria</p>
          <div v-if="!result.cohort.denominator" class="findings-empty" data-testid="findings-empty"><p>No projects in this group.</p><ElButton v-if="selection.value < 5" data-testid="findings-reset" @click="state.selectCohort({ ...selection, value: 5 })">Show one to five left</ElButton></div>
          <template v-else>
            <div class="requirements-table-scroll" role="region" aria-label="Remaining requirements table" tabindex="0">
              <table class="findings-table" :class="{ 'has-subset': selection.value > 1 }" data-testid="findings-table">
                <caption class="table-caption">Projects with each criterion remaining before {{ levels.find(level => level.value === selection.level)?.label }}</caption>
                <thead><tr>
                  <th scope="col">Criterion</th>
                  <th scope="col" data-testid="findings-sort-projects" :aria-sort="ariaSort('projects')"><button data-testid="findings-sort-projects-button" :class="{ 'active-sort': sort === 'projects' }" :aria-label="sortAction('projects', groupLabel)" @click="toggleSort('projects')">{{ groupLabel }}<span aria-hidden="true">{{ sort === 'projects' ? sortArrow : '↕' }}</span></button></th>
                  <th v-if="selection.value > 1" scope="col" data-testid="findings-sort-sole" :aria-sort="ariaSort('sole_remaining')"><button data-testid="findings-sort-sole-button" :class="{ 'active-sort': sort === 'sole_remaining' }" :aria-label="sortAction('sole_remaining', '1 left')" @click="toggleSort('sole_remaining')">1 left<span aria-hidden="true">{{ sort === 'sole_remaining' ? sortArrow : '↕' }}</span></button></th>
                </tr></thead>
                <tbody v-for="row in sorted" :key="row.criterion" :class="{ 'expanded-criterion': expanded === row.criterion }">
                  <tr data-testid="findings-row">
                    <th scope="row"><button class="requirement-name" data-testid="requirement-name" :aria-expanded="expanded === row.criterion" :aria-controls="elementId(row.criterion)" @click="expanded = expanded === row.criterion ? null : row.criterion"><span class="disclosure-arrow" aria-hidden="true">{{ expanded === row.criterion ? '▾' : '▸' }}</span><i>{{ study === 'baseline-requirements' ? criterionId(row.criterion) : criterionLabel(row.criterion) }}</i></button></th>
                    <td v-for="cell in countsFor(row)" :key="cell.field"><span class="aggregate-count">{{ cell.count.toLocaleString() }}</span><span class="cohort-share">{{ cell.share === null ? '—' : `${cell.share.toFixed(1)}%` }}</span><span class="share-bar study-remaining-track" aria-hidden="true"><i v-if="cell.share !== null" :style="{ width: `${Math.min(100, cell.share)}%` }" /></span></td>
                  </tr>
                  <tr v-if="expanded === row.criterion" :id="elementId(row.criterion)" data-testid="findings-wording"><td :colspan="columns" class="criterion-wording"><code>{{ criterionId(row.criterion) }}</code><p>{{ criterionDescription(row.description, row.rules) }}</p><CriterionRules v-if="row.rules" :rules="row.rules" /><a v-if="row.projects && searchFor(row)" :href="sharedSearchHash(searchFor(row)!)" data-testid="findings-responses" @click.exact.prevent="emit('responses', searchFor(row)!)">View these responses →</a></td></tr>
                </tbody>
              </table>
            </div>
            <p v-if="selection.value > 1" class="table-note">“1 left” is included in “{{ groupLabel }}”. Percentages use the full group of {{ result.cohort.denominator.toLocaleString() }} projects.</p>
          </template>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.explorer-heading { display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-4); margin-bottom: var(--space-5); }
h3 { margin: 0; font: var(--type-title); }
.explorer-heading .el-button { flex-shrink: 0; font: var(--type-caption); }
.findings-controls { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--space-5); padding: var(--space-4); background: var(--rr-blue-50); border: 1px solid var(--rr-line); }
fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
legend { font: var(--type-control); margin-bottom: var(--space-2); }
.level-choices { width: 100%; min-height: 38px; }
.threshold-control { display: flex; flex-direction: column; gap: var(--space-2); font: var(--type-control); }
.explorer-results { display: flow-root; }
.explorer-results > .message { margin-top: var(--space-4); }
.cohort-summary { margin: var(--space-4) 0 var(--space-3); font: var(--type-control); color: var(--rr-muted); font-variant-numeric: tabular-nums; }
.requirements-table-scroll { max-height: 34rem; overflow: auto; border: 1px solid var(--rr-line); border-radius: var(--card-radius); }
.findings-table { width: 100%; border-collapse: separate; border-spacing: 0; table-layout: fixed; font-variant-numeric: tabular-nums; }
.table-caption { text-align: left; padding: var(--space-3); font: var(--type-caption); color: var(--rr-muted); }
th, td { vertical-align: top; }
thead th { position: sticky; top: 0; z-index: 1; background: var(--rr-blue-50); padding: 0; border-block: 1px solid var(--rr-line); font: var(--type-label); }
thead th:first-child { text-align: left; width: 60%; padding: var(--space-3) var(--space-4); }
thead button { display: inline-flex; align-items: center; justify-content: end; gap: var(--space-2); min-height: 48px; width: 100%; border: 0; background: transparent; padding: var(--space-3); cursor: pointer; color: var(--rr-muted); font: var(--type-label); white-space: nowrap; }
thead button span { font-size: 1.125rem; }
thead button:hover, thead button.active-sort { color: var(--rr-accent); background: var(--rr-blue-100); }
tbody th, tbody td { border-bottom: 1px solid var(--rr-line); padding: var(--space-3); }
tbody th { text-align: left; font-weight: var(--weight-regular); }
tbody td { text-align: right; }
.requirement-name { display: flex; align-items: baseline; gap: var(--space-2); padding: var(--space-1) 0; width: 100%; border: 0; background: none; color: var(--rr-ink); text-align: left; cursor: pointer; font: var(--type-body); overflow-wrap: anywhere; hyphens: auto; }
.requirement-name:hover { color: var(--rr-accent); text-decoration: underline; text-underline-offset: 3px; }
.disclosure-arrow { flex: none; color: var(--rr-accent); font: var(--type-caption); }
.aggregate-count { font: var(--type-label); font-variant-numeric: tabular-nums; }
.cohort-share { display: block; font: var(--type-caption); font-variant-numeric: tabular-nums; color: var(--rr-muted); margin-top: var(--space-1); }
.share-bar { display: block; margin: var(--space-1) 0 0 auto; width: 100%; max-width: 120px; height: 6px; background: var(--rr-blue-100); }
.share-bar i { display: block; height: 100%; }
.expanded-criterion { background: var(--rr-blue-50); }
tbody .criterion-wording { text-align: left; padding: var(--space-4); }
.criterion-wording code { font: var(--type-caption); color: var(--rr-muted); overflow-wrap: anywhere; }
.criterion-wording p { margin: var(--space-2) 0 var(--space-3); max-width: 78ch; font: var(--type-body); }
.criterion-wording a { font: var(--type-control); }
.table-note { color: var(--rr-muted); font: var(--type-caption); margin: var(--space-3) 0 0; }
.findings-status, .findings-empty { margin: var(--space-4) 0; }
.findings-status { color: var(--rr-muted); font: var(--type-control); }
@media (max-width: 600px) {
  .findings-controls { grid-template-columns: 1fr; gap: var(--space-3); }
  .explorer-heading { flex-wrap: wrap; gap: var(--space-2); }
  thead th:first-child { width: 66%; padding: var(--space-3) var(--space-2); }
  .has-subset thead th:first-child { width: 52%; }
  thead button { padding: var(--space-3) var(--space-2); gap: var(--space-1); font-size: .8125rem; }
  tbody th, tbody td { padding: var(--space-3) var(--space-2); }
}
@media (max-width: 380px) {
  .has-subset thead button { flex-direction: column; align-items: flex-end; gap: 0; }
}
</style>
