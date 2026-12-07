<script setup lang="ts">
import './finding-layout.css'
import { ElButton, ElInput } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import { FINDING_TABLE_LIMITS } from '../finding-display'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import DataProvenance from './DataProvenance.vue'
import MappingChart from './MappingChart.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { criterionLabel } from '../findings'
import { mappingCsv, mappingRows, useMappingFindings, type MappingSort } from '../mapping-findings'
import type { MappingFilter, MappingOutcome, MappingPair } from '../mapping-findings-types'
import MappingDetail from './MappingDetail.vue'
import MappingEvidence from './MappingEvidence.vue'
import { useTableSort } from '../useTableSort'

const state = useMappingFindings()
const { selection, result, busy, error, selected, detail, detailBusy, detailError, filter, projects, evidenceBusy, evidenceError, evidenceTotal, hasMore } = state
const query = ref(''), showAll = ref(false)
const { sort, direction, sortArrow, toggleSort, ariaSort, sortAction } = useTableSort<MappingSort>('comparable')
const rows = computed(() => mappingRows(result.value?.pairs || [], query.value, sort.value, direction.value))
const visible = computed(() => showAll.value ? rows.value : rows.value.slice(0, FINDING_TABLE_LIMITS.mappings))
const comparison = ref<HTMLElement>(), evidence = ref<HTMLElement>()
let comparisonTrigger: HTMLElement | null = null
watch([result, query, sort, direction], () => { showAll.value = false })
async function inspect(row: MappingPair, outcome?: MappingOutcome) {
  comparisonTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
  state.openPair(row, outcome || (row.counts.disagree ? 'disagree' : 'agree'))
  await nextTick()
  comparison.value?.focus({ preventScroll: true })
  comparison.value?.scrollIntoView?.({ block: 'start' })
}
async function closeComparison() {
  state.closePair(); await nextTick()
  if (comparisonTrigger?.isConnected) {
    comparisonTrigger.focus({ preventScroll: true })
    comparisonTrigger.scrollIntoView?.({ block: 'nearest' })
  }
}
async function inspectSubset(value: MappingFilter) {
  state.filterEvidence(value); await nextTick()
  evidence.value?.focus({ preventScroll: true })
  evidence.value?.scrollIntoView?.({ block: 'start' })
}
function download() {
  if (!result.value) return
  const url = URL.createObjectURL(new Blob([mappingCsv(result.value, rows.value)], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url; link.download = `baseline-metal-${selection.value.population}-confidence-${selection.value.confidence}-${selection.value.reuse}.csv`
  link.click(); URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="mapping-findings">
    <header class="mapping-introduction finding-introduction">
      <div>
        <h2>Where do Baseline and Metal answers differ?</h2>
        <p>Compare recorded answers with the statuses proposed by upstream’s Baseline-to-Metal mapping.</p>
      </div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>
    <div class="mapping-controls study-controls">
      <label>
        Assessment population
        <FindingSelect
          v-model="selection.population"
          class="mapping-population"
          data-testid="mapping-population"
          id="mapping-population"
          label="Assessment population"
          :options="[
            { value: 'baseline', label: 'With Baseline answers' },
            { value: 'all', label: 'All assessments' },
          ]"
        />
      </label>
      <label>
        Minimum mapping confidence
        <FindingSelect
          v-model="selection.confidence"
          class="mapping-confidence"
          data-testid="mapping-confidence"
          id="mapping-confidence"
          label="Minimum mapping confidence"
          :options="[
            { value: 1, label: 'Weak or stronger' },
            { value: 2, label: 'Moderate or stronger' },
            { value: 3, label: 'Strong only' },
          ]"
        />
      </label>
      <label>
        Cross-references in explanations
        <FindingSelect
          v-model="selection.reuse"
          class="mapping-reuse"
          data-testid="mapping-reuse"
          aria-describedby="mapping-reference-help"
          id="mapping-reuse"
          label="Cross-references in explanations"
          :options="[
            { value: 'all', label: 'Include all' },
            { value: 'unmarked', label: 'Exclude cross-references' },
          ]"
        />
      </label>
      <label>
        Find a criterion
        <ElInput
          aria-label="Find a criterion"
          v-model="query"
          type="search"
          placeholder="e.g. tests or OSPS-QA"
          class="mapping-query"
          data-testid="mapping-query"
        />
      </label>
    </div>
    <p id="mapping-reference-help" class="mapping-guide">
      “Exclude cross-references” omits assessments where either explanation cites the other criterion’s ID or alias in
      square brackets, such as <code>[bus_factor]</code>.
    </p>
    <p v-if="busy" class="mapping-status" role="status">Reading the mapping analysis…</p>
    <div v-if="error" class="message mapping-status" role="alert">
      {{ error }}
      <ElButton data-testid="mapping-retry" native-type="button" @click="state.loadSummary">Retry mapping analysis</ElButton>
    </div>
    <template v-if="result">
      <div class="mapping-summary">
        <p>
          <strong>{{ result.pairs.length }} mapped criterion pairs</strong> across
          {{ result.population.selected.toLocaleString() }} assessments.<span>{{ result.population.baseline.toLocaleString() }} of
            {{ result.population.all.toLocaleString() }} assessments have at least one Baseline answer.</span>
        </p>
        <ElButton
          native-type="button"
          class="export-mappings"
          data-testid="export-mappings"
          :disabled="!rows.length"
          @click="download">Download table</ElButton>
      </div>
      <p class="mapping-guide">
        A comparison requires two answered criteria and a qualifying mapping rule. Unanswered targets are counted
        separately.
      </p>
      <MappingChart
        v-if="rows.length"
        :rows="rows"
        :sort="sort"
        :direction="direction"
        @sort="toggleSort"
        @select="inspect"
      />
      <p v-if="selection.reuse === 'unmarked'" class="reference-note" data-testid="reference-note">
        Cross-referenced assessments are excluded separately for each criterion pair.
      </p>
      <table v-if="rows.length" class="mapping-table" data-testid="mapping-table">
        <caption>
          {{
            rows.length
          }}
          {{
            rows.length === 1 ? 'pair' : 'pairs'
          }}<span v-if="query.trim()"> matching “{{ query.trim() }}”</span><span v-if="visible.length < rows.length">; showing the first {{ visible.length }}</span>. Select a pair to inspect its rules and answer combinations.<template v-if="FINDING_EVIDENCE_ENABLED">
            Select a count to inspect assessment evidence.</template>
        </caption>
        <thead>
          <tr>
            <th scope="col">Baseline → Metal</th>
            <th data-testid="mapping-sort-comparable" scope="col" :aria-sort="ariaSort('comparable')">
              <ElButton
                native-type="button"
                :class="{ 'active-sort': sort === 'comparable' }"
                :aria-label="sortAction('comparable', 'comparable assessments')"
                @click="toggleSort('comparable')">Compared<span v-if="sort === 'comparable'" aria-hidden="true"> {{ sortArrow }}</span></ElButton>
            </th>
            <th data-testid="mapping-sort-agree" scope="col" :aria-sort="ariaSort('agree')">
              <ElButton
                native-type="button"
                :class="{ 'active-sort': sort === 'agree' }"
                :aria-label="sortAction('agree', 'agreements')"
                @click="toggleSort('agree')">Agree<span v-if="sort === 'agree'" aria-hidden="true"> {{ sortArrow }}</span></ElButton>
            </th>
            <th data-testid="mapping-sort-disagree" scope="col" :aria-sort="ariaSort('disagree')">
              <ElButton
                native-type="button"
                :class="{ 'active-sort': sort === 'disagree' }"
                :aria-label="sortAction('disagree', 'discrepancies')"
                @click="toggleSort('disagree')">Differ<span v-if="sort === 'disagree'" aria-hidden="true"> {{ sortArrow }}</span></ElButton>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            data-testid="mapping-row"
            v-for="row in visible"
            :key="row.id"
            :class="{ 'selected-mapping': selected?.id === row.id }"
          >
            <th scope="row">
              <ElButton link native-type="button" class="pair-name" data-testid="pair-name" @click="inspect(row)"><span class="baseline-reference" data-testid="baseline-reference">{{ row.source.label }}</span><span>→ {{ criterionLabel(row.target.label) }}</span></ElButton>
            </th>
            <td class="compared-count">{{ row.counts.comparable.toLocaleString() }}</td>
            <td>
              <ElButton
                link
                :data-testid="`mapping-inspect-agree-${row.id}`"
                v-if="FINDING_EVIDENCE_ENABLED && row.counts.agree"
                native-type="button"
                class="mapping-count"
                :aria-label="`Inspect ${row.counts.agree} agreements for ${row.source.label} to ${row.target.label}`"
                @click="inspect(row, 'agree')">{{ row.counts.agree.toLocaleString() }}</ElButton><span v-else :class="row.counts.agree ? 'aggregate-count' : 'zero-count'">{{
                row.counts.agree.toLocaleString()
              }}</span>
            </td>
            <td>
              <ElButton
                link
                :data-testid="`mapping-inspect-disagree-${row.id}`"
                v-if="FINDING_EVIDENCE_ENABLED && row.counts.disagree"
                native-type="button"
                class="mapping-count"
                :aria-label="`Inspect ${row.counts.disagree} discrepancies for ${row.source.label} to ${row.target.label}`"
                @click="inspect(row, 'disagree')">{{ row.counts.disagree.toLocaleString() }}</ElButton><span v-else :class="row.counts.disagree ? 'aggregate-count' : 'zero-count'">{{
                row.counts.disagree.toLocaleString()
              }}</span><span class="mapping-share" data-testid="mapping-share">{{
                row.disagreement_percent === null ? '—' : `${row.disagreement_percent.toFixed(1)}%`
              }}</span><span class="share-bar" aria-hidden="true"><i :style="{ width: `${row.disagreement_percent || 0}%` }"
              /></span>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-else class="mapping-empty" data-testid="mapping-empty">
        <h3>No mapped criteria match.</h3>
        <p>Try a criterion identifier or a word from its description.</p>
        <ElButton native-type="button" @click="query = ''">Show all mapped pairs</ElButton>
      </div>
      <div v-if="rows.length > FINDING_TABLE_LIMITS.mappings" class="all-mappings">
        <ElButton data-testid="mapping-show-all" native-type="button" @click="showAll = !showAll">{{
          showAll ? `Show first ${FINDING_TABLE_LIMITS.mappings}` : `Show all ${rows.length} pairs`
        }}</ElButton>
      </div>
      <p class="table-note" data-testid="table-note">
        The percentage beneath “Differ” is the share of comparable assessments whose Metal answer differs from the
        mapped proposal. A project can appear in many rows, so counts across rows are not distinct project totals.
      </p>

      <div v-if="selected" ref="comparison" tabindex="-1">
        <MappingDetail
          :pair="selected"
          :detail="detail"
          :busy="detailBusy"
          :error="detailError"
          @close="closeComparison"
          @retry="state.loadDetail"
          @inspect="inspectSubset"
        />
        <div v-if="FINDING_EVIDENCE_ENABLED" ref="evidence" tabindex="-1">
          <MappingEvidence
            :pair="selected"
            :filter="filter"
            :projects="projects"
            :busy="evidenceBusy"
            :error="evidenceError"
            :total="evidenceTotal"
            :has-more="hasMore"
            @filter="state.filterEvidence"
            @more="state.more"
            @retry="state.retryEvidence"
          />
        </div>
      </div>

      <AnimatedDisclosure class="mapping-method" data-testid="mapping-method" label="How to read this analysis">
        <p>
          The map proposes Metal answer statuses from individual Baseline answers. It is directional and does not
          declare the criteria equivalent. This study compares each mapped pair separately; it does not reproduce
          upstream’s choice between competing proposals for one target.
        </p>
        <p>
          Confidence is status-specific: weak, moderate, or strong. Zero means no inference. These categories are
          upstream judgments, not probabilities. N/A is an answered status and may have a different rule from Met or
          Unmet.
        </p>
        <p>Agreements and discrepancies compare answer statuses.</p>
        <p>
          <a
            :href="`https://github.com/ossf/best-practices-badge/blob/${result.snapshot.mapping_revision}/criteria/baseline_to_metal_map.yml`"
            target="_blank"
            rel="noopener noreferrer">Read the pinned upstream mapping</a>
        </p>
      </AnimatedDisclosure>
    </template>
  </div>
</template>

<style scoped>
.mapping-findings { padding: var(--space-6); background: var(--rr-surface); box-shadow: var(--rr-shadow); border-radius: 0 0 4px 4px; }
.mapping-introduction { margin-bottom: var(--space-6); }
h2 { margin: 0 0 var(--space-2); font: var(--type-title); }
.mapping-introduction p { margin: 0; max-width: 55ch; color: var(--rr-muted); }
.mapping-controls { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-4); padding: var(--space-5); border: 1px solid var(--rr-line); }
.mapping-controls label { display: flex; flex-direction: column; gap: var(--space-2); font: var(--type-control); min-width: 0; }
.mapping-summary { display: flex; align-items: start; justify-content: space-between; gap: var(--space-4); margin-top: var(--space-5); }
.mapping-summary p { margin: 0; font: var(--type-intro); }
.mapping-summary span { display: block; color: var(--rr-muted); font: var(--type-helper); margin-top: var(--space-1); }
.export-mappings { flex-shrink: 0; font: var(--type-caption); padding: var(--space-1) var(--space-2); }
.mapping-guide, .reference-note, .table-note { color: var(--rr-muted); font: var(--type-helper); }
.mapping-guide { margin: var(--space-3) 0 var(--space-4); }
.mapping-table { width: 100%; border-collapse: collapse; table-layout: fixed; font-variant-numeric: tabular-nums; }
caption { text-align: left; font: var(--type-caption); color: var(--rr-muted); padding-bottom: var(--space-3); }
th, td { text-align: left; vertical-align: top; }
thead th { width: 18%; font: var(--type-label); background: var(--rr-blue-50); border-bottom: 1px solid var(--rr-line-strong); padding: var(--space-3); }
thead th:first-child { width: 46%; }
thead button { border: 0; background: none; font: inherit; padding: 0; text-align: left; }
.active-sort { text-decoration: underline; text-underline-offset: 3px; }
tbody th, tbody td { border-bottom: 1px solid var(--rr-line); padding: var(--space-4) var(--space-3); }
.pair-name { border: 0; background: none; padding: 0; text-align: left; font: var(--type-body); font-weight: var(--weight-strong); overflow-wrap: anywhere; }
.pair-name:hover { color: var(--rr-accent); text-decoration: underline; }
.pair-name span { display: block; }
.baseline-reference { font: var(--type-caption); color: var(--rr-muted); margin-bottom: var(--space-1); }
.mapping-count { border: 0; background: none; padding: 0; color: var(--rr-accent); font: var(--type-label); text-decoration: underline; text-underline-offset: 3px; }
.mapping-share { display: block; font: var(--type-caption); color: var(--rr-muted); margin-top: var(--space-1); }
.share-bar { display: block; height: 3px; width: 80%; background: var(--rr-line); margin: var(--space-1) 0; }
.share-bar i { display: block; height: 100%; background: var(--rr-accent); }
.compared-count, .zero-count { font: var(--type-control); color: var(--rr-muted); }
.selected-mapping { background: var(--rr-sunk); }
.selected-mapping > :first-child { box-shadow: inset 3px 0 var(--rr-accent); }
.all-mappings { margin: var(--space-4) 0; text-align: center; }
.all-mappings button { font: var(--type-caption); }
.mapping-status { margin: var(--space-5) 0; }
.mapping-empty { padding: var(--space-4) 0; }
.mapping-empty h3 { margin: 0; font: var(--type-heading); }
.mapping-method { margin-top: var(--space-6); padding: var(--space-5); border: 1px solid var(--rr-line); border-radius: var(--card-radius); background: var(--rr-blue-50); color: var(--rr-muted); }
.mapping-method :deep(summary) { cursor: pointer; color: var(--rr-ink); font: var(--type-control); }
.mapping-method p { margin: var(--space-3) 0; max-width: 75ch; }
@media (max-width: 500px) { .mapping-findings { padding: var(--space-4); } .mapping-controls { grid-template-columns: 1fr; } .mapping-summary { flex-wrap: wrap; } thead th, tbody th, tbody td { padding-inline: var(--space-2); } thead th { width: 20%; font-size: .75rem; } thead th:first-child { width: 40%; } .baseline-reference, .mapping-share { font-size: .75rem; } .pair-name { font-size: 1rem; } }
.mapping-table :is(thead th:not(:first-child), tbody td) { text-align: right; }
.mapping-table .share-bar { margin-left: auto; }
@media (max-width: 600px) { .mapping-controls { padding: var(--space-4); } }
.mapping-table :is(th, td, button, span, strong, small, dd) { font-variant-numeric: tabular-nums; }
</style>
