<script setup lang="ts">
import { FINDING_TABLE_LIMITS } from '../finding-display'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import DataProvenance from './DataProvenance.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import { computed, nextTick, ref } from 'vue'
import AssessmentLink from './AssessmentLink.vue'
import { useCouplingFindings } from '../coupling-findings'
import type { CouplingFilter, CouplingPair } from '../coupling-findings-types'
import CouplingPlot from './CouplingPlot.vue'
import CouplingDetail from './CouplingDetail.vue'
const state = useCouplingFindings()
const { selection, result, busy, error, selected, detail, detailBusy, detailError, filter, projects, evidenceBusy, evidenceError, total, hasMore, exportBusy, exportError } = state
const showAll = ref(false), detailElement = ref<HTMLElement>()
const criteria = computed(() => new Map(result.value?.criteria.map(item => [item.id, item])))
const label = (id: string) => criteria.value.get(id)?.label || id
const rows = computed(() => showAll.value ? result.value?.pairs || [] : (result.value?.pairs || []).slice(0, FINDING_TABLE_LIMITS.coupling))
let trigger: HTMLElement | SVGElement | null = null
async function inspect(pair: CouplingPair) {
  trigger = document.activeElement as HTMLElement
  state.openPair(pair); await nextTick(); detailElement.value?.focus()
}
async function close() { state.closePair(); await nextTick(); trigger?.focus() }
function outcome(event: Event) { state.filterEvidence({ outcome: (event.target as HTMLSelectElement).value as CouplingFilter['outcome'] }) }
</script>

<template>
  <div class="research-study coupling-findings">
    <header class="study-introduction finding-introduction"><div><h2>Which criteria move together?</h2><p>Explore associations between recorded Met and Unmet answers, within and across badge levels.</p></div><DataProvenance v-if="result" :timing="result.snapshot" /></header>
    <div class="research-controls">
      <label>Assessment population<select v-model="selection.population" class="coupling-population" data-testid="coupling-population"><option value="all">All assessments</option><option value="badge">At least Passing</option><option value="in-progress">Below Passing</option></select></label>
      <label>Criterion track<select v-model="selection.track" class="coupling-track" data-testid="coupling-track"><option value="all">All tracks</option><option value="metal">Metal only</option><option value="baseline">Baseline only</option></select></label>
      <label>Pair relationship<select v-model="selection.scope" class="coupling-scope" data-testid="coupling-scope"><option value="all">All pairs</option><option value="within-level">Share a badge level</option><option value="cross-level">Different levels, same track</option><option value="cross-track">Baseline ↔ Metal</option></select></label>
      <label>Cross-references in explanations<select v-model="selection.reuse" class="coupling-reuse" data-testid="coupling-reuse" aria-describedby="coupling-reference-help"><option value="all">Include all</option><option value="unmarked">Exclude cross-references</option></select></label>
      <label>Minimum comparable assessments<input v-model.number.lazy="selection.min_n" type="number" min="1" :max="result?.population.all || 14662" class="coupling-min-n" data-testid="coupling-min-n"></label>
      <label>Minimum of each answer state<input v-model.number.lazy="selection.min_state" type="number" min="1" :max="result?.population.all || 14662" class="coupling-min-state" data-testid="coupling-min-state"></label>
      <label>Rank by<select v-model="selection.sort" class="coupling-sort" data-testid="coupling-sort"><option value="phi">Same answers (φ)</option><option value="inverse">Opposite answers (φ)</option><option value="agreement">Raw agreement</option><option value="support">Comparable assessments</option></select></label>
      <label>Find a criterion<input v-model.lazy="selection.q" type="search" placeholder="e.g. testing or crypto" class="coupling-query" data-testid="coupling-query"></label>
    </div>
    <p id="coupling-reference-help" class="research-note">“Exclude cross-references” omits assessments where either explanation cites the other criterion’s ID or alias in square brackets, such as <code>[bus_factor]</code>.</p>
    <p class="research-note">The minimum state count applies separately to Met and Unmet for each criterion among comparable assessments. These adjustable cutoffs avoid ranking a pair from only a handful of less-common answers.</p>
    <p v-if="busy" role="status">Reading the coupling analysis…</p>
    <div v-if="error" class="message" role="alert">{{ error }} <button data-testid="coupling-retry" type="button" @click="state.loadSummary">Retry coupling analysis</button></div>
    <template v-if="result">
      <div class="research-summary"><p><strong>{{ result.eligible_pairs.toLocaleString() }} eligible criterion pairs</strong> across {{ result.population.selected.toLocaleString() }} assessments.</p><button data-testid="coupling-export" type="button" :disabled="exportBusy || !result.eligible_pairs" @click="state.exportCsv">{{ exportBusy ? 'Preparing export…' : 'Download full ranking' }}</button></div>
      <div v-if="exportError" role="alert">{{ exportError }} <button data-testid="coupling-export-retry" type="button" @click="state.exportCsv">Retry export</button></div>
      <p class="research-note">φ (phi) measures how strongly Met and Unmet answers vary together: +1 means they always match, −1 means they always differ, and 0 means no association. N/A and unanswered statuses are excluded from this ranking.</p>
      <CouplingPlot v-if="result.pairs.length" :pairs="result.pairs" :selected="selected?.id" :label="label" @select="inspect" />
      <table v-if="rows.length" class="research-table coupling-table" data-testid="coupling-table"><caption>{{ result.pairs.length.toLocaleString() }} pairs returned; showing {{ rows.length }}. The export includes all {{ result.eligible_pairs.toLocaleString() }} eligible pairs. Select a pair to inspect its criteria and answer combinations.</caption><thead><tr><th scope="col">Criterion pair</th><th scope="col" aria-label="Association coefficient (phi)">φ (phi)</th><th scope="col">Agree</th><th scope="col">Compared</th></tr></thead><tbody><tr data-testid="coupling-row" v-for="pair in rows" :key="pair.id" :class="{ selected: pair.id === selected?.id }"><th scope="row"><button type="button" class="coupling-pair" data-testid="coupling-pair" :aria-label="`Inspect ${label(pair.a)} and ${label(pair.b)}`" @click="inspect(pair)"><span class="pair-label">{{ label(pair.a) }}</span><span class="pair-label">↔ {{ label(pair.b) }}</span></button><span class="muted-line">{{ criteria.get(pair.a)?.levels.join(', ') }} ↔ {{ criteria.get(pair.b)?.levels.join(', ') }}</span></th><td>{{ pair.phi?.toFixed(3) ?? '—' }}</td><td>{{ pair.agreement_percent?.toFixed(1) ?? '—' }}%</td><td>{{ pair.n.toLocaleString() }}</td></tr></tbody></table>
      <div v-if="result.pairs.length > FINDING_TABLE_LIMITS.coupling" class="research-more"><button data-testid="coupling-show-all" type="button" @click="showAll = !showAll">{{ showAll ? `Show first ${FINDING_TABLE_LIMITS.coupling}` : `Show all ${result.pairs.length} returned pairs` }}</button></div>
      <p v-if="!rows.length" class="coupling-empty">No criterion pairs meet these filters. Try reducing the minimum counts or widening the pair relationship.</p>
    </template>
    <section v-if="selected" ref="detailElement" class="research-detail" data-testid="research-detail" tabindex="-1" aria-labelledby="coupling-detail-heading"><header class="detail-heading"><h3 id="coupling-detail-heading">{{ label(selected.a) }} ↔ {{ label(selected.b) }}</h3><button type="button" class="close-coupling" data-testid="close-coupling" @click="close">Close comparison</button></header><p v-if="detailBusy" role="status">Opening the comparison…</p><div v-if="detailError" role="alert">{{ detailError }} <button data-testid="coupling-detail-retry" type="button" @click="state.loadDetail">Retry comparison</button></div><CouplingDetail v-if="detail" :detail="detail" @inspect="state.filterEvidence" />
      <section v-if="FINDING_EVIDENCE_ENABLED" class="research-evidence coupling-evidence" data-testid="coupling-evidence" aria-labelledby="coupling-evidence-heading" :aria-busy="evidenceBusy"><div class="evidence-controls"><h4 id="coupling-evidence-heading">Assessment evidence</h4><label>Inspect<select data-testid="coupling-evidence-filter" :value="filter.outcome" @change="outcome"><option value="all">All answer combinations</option><option value="agree">Binary agreements</option><option value="disagree">Binary disagreements</option></select></label></div>
        <p v-if="filter.a_status" class="matrix-filter" data-testid="matrix-filter">Selected cell: A {{ filter.a_status }} / B {{ filter.b_status }}. <button data-testid="coupling-clear-cell" type="button" @click="state.filterEvidence({ outcome: 'all' })">Clear cell filter</button></p>
        <p v-if="evidenceBusy && !projects.length" role="status">Opening the assessments…</p><div v-if="evidenceError" role="alert">{{ evidenceError }} <button data-testid="coupling-evidence-retry" type="button" @click="state.retryEvidence">Retry evidence</button></div><p v-if="!evidenceBusy && !evidenceError" role="status">{{ total.toLocaleString() }} assessments; showing {{ projects.length.toLocaleString() }}</p>
        <ol class="research-evidence-list" data-testid="research-evidence-list"><li data-testid="coupling-evidence-entry" v-for="project in projects" :key="project.id">
          <header><h5><AssessmentLink :project-id="project.id">{{ project.name || `Project ${project.id}` }}</AssessmentLink></h5><span class="project-reference">No. {{ project.id }}</span></header>
          <div class="answer-comparison" data-testid="answer-comparison"><section v-for="side in ['a', 'b'] as const" :key="side"><h6>{{ side.toUpperCase() }} · {{ label(selected[side]) }} · {{ project[side].status === '?' ? 'Unanswered' : project[side].status }}</h6><p class="answer-text" data-testid="answer-text">{{ project[side].text || 'No explanation recorded.' }}</p><AssessmentLink :project-id="project.id" :criterion="selected[side]" :level="criteria.get(selected[side])?.levels[0]">View response ↗</AssessmentLink></section></div>
          <p v-if="project.project_entry_attribution" class="research-note">{{ project.project_entry_attribution }} · {{ project.project_entry_license }}</p>
        </li></ol>
        <div v-if="hasMore" class="research-more"><button data-testid="coupling-evidence-more" type="button" :disabled="evidenceBusy" @click="state.more">{{ evidenceBusy ? 'Loading assessments…' : 'Load more assessments' }}</button></div>
      </section>
    </section>
    <AnimatedDisclosure class="research-method" label="How to read this analysis"><p>Each distinct criterion ID appears once, even if used at multiple levels. Badge-achievement prerequisites are excluded. Rankings use Pearson’s binary association coefficient (φ), with a separate minimum for each criterion’s Met and Unmet counts. Shared-level pairs overlap at least one level; different-level pairs have no shared level within one track. Cross-track pairs compare Baseline with Metal.</p><p>Associations compare Met and Unmet answer statuses. Missing and N/A answers remain visible in the full matrix.</p><p>The adjustable support thresholds are exploratory choices, not significance tests.</p></AnimatedDisclosure>
  </div>
</template>

<style scoped src="./finding-layout.css"></style>
<style scoped src="./research-study.css"></style>
