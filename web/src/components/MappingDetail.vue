<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import { ElButton } from 'element-plus'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import { confidenceLabel } from '../mapping-findings'
import type { MappingCriterion, MappingFilter, MappingPair, MappingPairResult, MappingStatus } from '../mapping-findings-types'
defineProps<{ pair: MappingPair; detail: MappingPairResult | null; busy: boolean; error: string }>()
const emit = defineEmits<{ close: []; retry: []; inspect: [MappingFilter] }>()
function wording(criterion: MappingCriterion) { return criterion.wording || [{ level: criterion.levels.join(', '), description: criterion.description, met_url_required: criterion.met_url_required }] }
function cell(source: MappingStatus, target: MappingStatus) { emit('inspect', { outcome: 'all', source_status: source, target_status: target }) }
</script>

<template>
  <section class="mapping-detail" data-testid="mapping-detail" aria-labelledby="mapping-detail-heading" :aria-busy="busy">
    <header class="detail-heading"><div><h3 id="mapping-detail-heading">{{ pair.source.label }} <span aria-label="maps to">→</span> {{ pair.target.label }}</h3><p>Read the two requirements alongside the proposed answer mapping.</p></div><ElButton native-type="button" class="close-mapping" data-testid="close-mapping" @click="emit('close')">Close comparison</ElButton></header>
    <div class="criterion-comparison" data-testid="criterion-comparison">
      <section><h4>Baseline source</h4><p class="criterion-id">{{ pair.source.id }}</p><div v-for="entry in wording(pair.source)" :key="entry.level"><p class="criterion-level">{{ entry.level }}</p><p>{{ criterionDescription(entry.description, entry) }}</p></div></section>
      <section><h4>Metal target</h4><p class="criterion-id">{{ pair.target.id }}</p><div v-for="entry in wording(pair.target)" :key="entry.level"><p class="criterion-level">{{ entry.level }}</p><p>{{ criterionDescription(entry.description, entry) }}</p></div></section>
    </div>
    <table class="mapping-rules" data-testid="mapping-rules"><caption>Upstream rules for this direction</caption><thead><tr><th scope="col">Baseline answer</th><th scope="col">Proposed Metal answer</th><th scope="col">Confidence</th></tr></thead><tbody><tr v-for="rule in pair.rules" :key="rule.source_status"><th scope="row">{{ rule.source_status }}</th><td>{{ rule.confidence ? rule.target_status : 'No proposal' }}</td><td>{{ confidenceLabel(rule.confidence) }}</td></tr></tbody></table>
    <p class="detail-note">Confidence is an upstream judgment of the relationship, not a probability or an assessment of the project’s evidence.</p>
    <p v-if="busy" role="status">Reading the answer matrix…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton native-type="button" data-testid="mapping-detail-retry" @click="emit('retry')">Retry comparison</ElButton></div>
    <template v-if="detail">
      <dl class="comparison-counts" data-testid="comparison-counts">
        <div><dt>Baseline unanswered</dt><dd>{{ pair.counts.no_source.toLocaleString() }}</dd></div>
        <div><dt>Below confidence threshold or no inference</dt><dd>{{ pair.counts.skipped.toLocaleString() }}</dd></div>
        <div><dt>Metal unanswered after a qualifying source</dt><dd><ElButton link data-testid="mapping-missing-target" v-if="FINDING_EVIDENCE_ENABLED && pair.counts.missing_target" native-type="button" @click="emit('inspect', { outcome: 'missing_target' })">{{ pair.counts.missing_target.toLocaleString() }}</ElButton><span v-else>{{ pair.counts.missing_target.toLocaleString() }}</span></dd></div>
        <div><dt>Comparable answered pairs</dt><dd>{{ pair.counts.comparable.toLocaleString() }}</dd></div>
        <div v-if="pair.counts.marked_excluded"><dt>Excluded cross-references for this pair</dt><dd>{{ pair.counts.marked_excluded.toLocaleString() }}</dd></div>
      </dl>
      <table class="mapping-matrix" data-testid="mapping-matrix"><caption>Recorded answer combinations · {{ pair.counts.population.toLocaleString() }} assessments. Rows are Baseline; columns are Metal. ? means unanswered.</caption><thead><tr><th scope="col">Baseline ↓<br>Metal →</th><th v-for="status in detail.pair.matrix.statuses" :key="status" scope="col" :aria-label="status === '?' ? 'Unanswered' : undefined">{{ status }}</th></tr></thead><tbody><tr v-for="(source, sourceIndex) in detail.pair.matrix.statuses" :key="source"><th scope="row" :aria-label="source === '?' ? 'Unanswered' : undefined">{{ source }}</th><td v-for="(target, targetIndex) in detail.pair.matrix.statuses" :key="target"><ElButton link :data-testid="`mapping-cell-${source}-${target}`" v-if="FINDING_EVIDENCE_ENABLED && detail.pair.matrix.cells[sourceIndex]![targetIndex]" native-type="button" :aria-label="`Inspect Baseline ${source} / Metal ${target}: ${detail.pair.matrix.cells[sourceIndex]![targetIndex]} assessments`" @click="cell(source, target)">{{ detail.pair.matrix.cells[sourceIndex]![targetIndex]!.toLocaleString() }}</ElButton><span v-else>{{ detail.pair.matrix.cells[sourceIndex]![targetIndex]!.toLocaleString() }}</span></td></tr></tbody></table>
      <p class="detail-note">This matrix includes all answer combinations in the selected population after the cross-reference filter. The confidence threshold applies to agreement and discrepancy counts, not to the matrix. <template v-if="FINDING_EVIDENCE_ENABLED">Select a cell to inspect its exact assessments.</template></p>
    </template>
  </section>
</template>

<style scoped>
.mapping-detail { margin-top: var(--space-6); padding-top: var(--space-5); border-top: 3px solid var(--rr-rule); }
.detail-heading { display: flex; justify-content: space-between; align-items: start; gap: var(--space-4); }
h3 { margin: 0; font: var(--type-heading); overflow-wrap: anywhere; }
.detail-heading p { margin: var(--space-2) 0 var(--space-4); color: var(--rr-muted); }
.close-mapping { flex-shrink: 0; font: var(--type-caption); padding: var(--space-1) var(--space-2); }
.criterion-comparison { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-5); margin: var(--space-4) 0; }
.criterion-comparison section { min-width: 0; }
h4 { font: var(--type-label); margin: 0; }
.criterion-id, .criterion-level { font: var(--type-caption); color: var(--rr-muted); overflow-wrap: anywhere; }
.criterion-comparison p { margin: var(--space-2) 0; }
.criterion-level { margin-top: var(--space-4) !important; }
table { width: 100%; table-layout: fixed; border-collapse: collapse; margin-top: var(--space-4); }
caption { text-align: left; color: var(--rr-muted); font: var(--type-helper); padding-bottom: var(--space-2); }
th, td { text-align: left; vertical-align: top; padding: var(--space-2); border-bottom: 1px solid var(--rr-line); }
thead th { font: var(--type-caption); border-bottom: 2px solid var(--rr-rule); }
tbody th { font-weight: var(--weight-regular); }
.mapping-matrix { font: var(--type-control); }
.mapping-matrix th { overflow-wrap: anywhere; }
.mapping-matrix th:first-child { width: 28%; }
.mapping-matrix td { background: var(--rr-sunk); }
.mapping-matrix td span { color: var(--rr-muted); }
.mapping-matrix button, .comparison-counts button { padding: 0; border: 0; background: none; color: var(--rr-accent); font: inherit; text-decoration: underline; text-underline-offset: 3px; }
.comparison-counts { max-width: 620px; margin: var(--space-5) 0; }
.comparison-counts > div { display: flex; justify-content: space-between; gap: var(--space-4); padding: var(--space-1) 0; border-bottom: 1px solid var(--rr-line); }
.comparison-counts dd { margin: 0; font: var(--type-control); }
.detail-note { color: var(--rr-muted); font: var(--type-helper); margin: var(--space-3) 0; }
@media (max-width: 600px) { .detail-heading { flex-wrap: wrap; } .criterion-comparison { grid-template-columns: 1fr; gap: var(--space-4); } .mapping-matrix { font-size: .875rem; } .mapping-matrix th, .mapping-matrix td { padding: var(--space-2) var(--space-1); } .mapping-matrix thead th { font-size: .75rem; } }
:is(.mapping-matrix, .comparison-counts) :is(th, td, button, span, strong, small, dd) { font-variant-numeric: tabular-nums; }
</style>
