<script setup lang="ts">
import DataProvenance from './DataProvenance.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import CriterionDetails from './CriterionDetails.vue'
import MissingUrlChart from './MissingUrlChart.vue'
import { computed } from 'vue'
import { criterionLabel } from '../findings'
import { downloadResearch } from '../coupling-findings'
import { languageLevels } from '../language-findings'
import { missingUrlCsv, useMissingUrlFindings } from '../missing-url-findings'

const { result, busy, error, level, only, levels, totals, rows, distribution, count, load } = useMissingUrlFindings()
const levelLabel = (value: string) => languageLevels.find(item => item.value === value)!.label
const distributionMaximum = computed(() => Math.max(1, ...distribution.value.map(row => row.assessments)))
function download() {
  downloadResearch(missingUrlCsv(rows.value, only.value), `missing-urls-${level.value}${only.value ? '-only-remaining' : ''}.csv`)
}
</script>

<template>
  <div class="research-study missing-url-findings">
    <header class="url-introduction finding-introduction">
      <div><h2>Incompleteness and URLs</h2><p>Met answers with qualifying explanations that lack required URLs.</p></div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>
    <p v-if="busy" role="status">Reading the URL analysis…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <button type="button" data-testid="url-retry" @click="load">Retry analysis</button></div>
    <template v-if="result">
      <label class="url-level" data-testid="url-level">Next badge<select data-testid="url-level-select" v-model="level"><option value="all">All levels</option><option v-for="item in languageLevels" :key="item.value" :value="item.value">{{ item.label }}</option></select></label>
      <p class="url-summary" data-testid="url-summary"><strong>{{ totals.assessments.toLocaleString() }}</strong> assessments have <strong>{{ totals.responses.toLocaleString() }}</strong> responses missing required URLs. For <strong>{{ totals.only.toLocaleString() }}</strong> assessments, these are the only remaining conditions.</p>
      <MissingUrlChart :levels="levels" />
      <table class="research-table url-levels" data-testid="url-levels">
        <caption>Assessments by next badge</caption>
        <thead><tr><th scope="col">Badge</th><th scope="col">Examined</th><th scope="col">Affected</th><th scope="col">Responses</th><th scope="col">Only URLs remain</th></tr></thead>
        <tbody><tr data-testid="url-level-row" v-for="row in levels" :key="row.level"><th scope="row">{{ levelLabel(row.level) }}</th><td>{{ row.verified_assessments.toLocaleString() }}</td><td>{{ row.justification_qualified_assessments.toLocaleString() }}</td><td>{{ row.justification_qualified_responses.toLocaleString() }}</td><td>{{ row.assessments_with_only_qualified_url_conditions.toLocaleString() }}</td></tr></tbody>
      </table>
      <section class="url-completion" data-testid="url-completion" aria-labelledby="url-completion-heading">
        <h3 id="url-completion-heading">When URLs are the only remaining conditions</h3>
        <table v-if="distribution.length" class="research-table url-distribution" data-testid="url-distribution"><caption>Count scale: 0–{{ distributionMaximum.toLocaleString() }} assessments</caption><thead><tr><th scope="col">Conditions missing a URL</th><th scope="col">Assessments</th></tr></thead><tbody><tr data-testid="url-distribution-row" v-for="row in distribution" :key="row.urls"><th scope="row">{{ row.urls }}</th><td><span>{{ row.assessments.toLocaleString() }}</span><span class="distribution-track" aria-hidden="true"><i :style="{ width: `${row.assessments / distributionMaximum * 100}%` }" /></span></td></tr></tbody></table>
        <p v-else>No assessments at this level have only URL conditions remaining.</p>
      </section>
      <section class="url-ranking" aria-labelledby="url-ranking-heading">
        <div class="url-ranking-heading"><h3 id="url-ranking-heading">Affected criteria</h3><button type="button" class="url-export" data-testid="url-export" @click="download">Download CSV</button></div>
        <label class="url-only" data-testid="url-only"><input data-testid="url-only-toggle" v-model="only" type="checkbox">Only remaining conditions</label>
        <p v-if="only" class="research-note">Counts assessments whose remaining conditions all lack required URLs.</p>
        <table v-if="rows.length" class="research-table url-criteria" data-testid="url-criteria"><caption>{{ only ? 'Criteria in assessments with only URL conditions remaining' : 'Criteria with missing required URLs' }}</caption><thead><tr><th scope="col">Criterion</th><th scope="col">Badge</th><th scope="col">Assessments</th></tr></thead><tbody><tr data-testid="url-criterion-row" :data-criterion="row.criterion" v-for="row in rows" :key="`${row.level}-${row.criterion}`"><th scope="row">{{ criterionLabel(row.criterion) }}<CriterionDetails :criterion="row.criterion" :level="row.level" /></th><td>{{ levelLabel(row.level) }}</td><td data-testid="url-criterion-count">{{ count(row).toLocaleString() }}</td></tr></tbody></table>
        <p v-else class="url-empty" data-testid="url-empty" role="status">No criteria match this selection.</p>
      </section>
      <AnimatedDisclosure class="research-method" label="How this is counted">
        <p>Includes incomplete assessments with all preceding badge levels complete. Counts use Met answers that pass the justification check and fail the required-URL check. Generated hints and explanations shorter than five characters are excluded.</p>
        <p>“Only URLs remain” requires every unsatisfied condition at that level to be one of these answers. Each assessment is counted once per criterion. The examined totals exclude assessments whose reconstructed scores differ from the recorded scores.</p>
      </AnimatedDisclosure>
    </template>
  </div>
</template>

<style scoped src="./finding-layout.css"></style>
<style scoped src="./research-study.css"></style>
<style scoped>
h2 { margin: 0 0 var(--space-2); font: var(--type-title); }
.url-introduction p { margin: 0; color: var(--rr-muted); }
.url-level { display: flex; align-items: center; gap: var(--space-3); margin: var(--space-5) 0; font: var(--type-control); }
.url-level select { padding: var(--space-2); font: inherit; }
.url-summary { max-width: 70ch; }
.url-levels th:first-child { width: 20%; }
.url-levels td, .url-levels th:not(:first-child), .url-criteria td:last-child, .url-criteria th:last-child, .url-distribution td { text-align: right; }
.url-completion, .url-ranking { margin-top: var(--space-6); }
h3 { margin: 0; font: var(--type-heading); }
.url-distribution { max-width: 32rem; }
.url-distribution th:first-child { width: 55%; }
.distribution-track { display: block; height: .5rem; background: var(--rr-line); margin-top: var(--space-1); }
.distribution-track i { display: block; height: 100%; background: var(--rr-accent); }
.url-ranking-heading { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: var(--space-3); }
.url-export { padding: var(--space-1) var(--space-2); font: var(--type-caption); }
.url-only { display: flex; align-items: center; gap: var(--space-2); margin-top: var(--space-3); font: var(--type-control); cursor: pointer; }
.url-only input { width: 17px; height: 17px; margin: 0; }
.url-criteria th:first-child { width: 60%; }
@media (max-width: 500px) { .url-levels th, .url-levels td { font-size: .7rem; } .url-criteria th:first-child { width: 52%; } }
</style>
