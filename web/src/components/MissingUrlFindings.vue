<script setup lang="ts">
import './finding-layout.css'
import { computed } from 'vue'
import { ElButton } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import DataProvenance from './DataProvenance.vue'
import CriterionDetails from './CriterionDetails.vue'
import { criterionLabel } from '../findings'
import { languageLevels } from '../language-findings'
import { useMissingUrlFindings } from '../missing-url-findings'
import { projectRepositoryUrl } from '../project-links'
import { missingUrlResponseSearch } from '../finding-response-search'
import { sharedSearchHash } from '../search-sharing'
import type { Selection } from '../types'

const emit = defineEmits<{ responses: [Selection] }>()
const { result, busy, error, level, missingLinkRows, load } = useMissingUrlFindings('passing')
const badges = computed(() => (result.value?.levels ?? []).map(row => ({
  level: row.level,
  label: languageLevels.find(item => item.value === row.level)!.label,
  total: row.assessments_with_only_qualified_url_conditions,
  single: row.only_url_condition_count_distribution['1'] ?? 0,
})))
const total = computed(() => badges.value.reduce((sum, row) => sum + row.total, 0))
const single = computed(() => badges.value.reduce((sum, row) => sum + row.single, 0))
const leadingRows = computed(() => missingLinkRows.value.slice(0, 5))
const levelLabel = (value: string) => languageLevels.find(item => item.value === value)!.label
</script>

<template>
  <article class="missing-url-story" data-testid="missing-url-story">
    <header class="url-introduction finding-introduction">
      <div>
        <p class="story-kicker">03 / Missing URLs</p>
        <h2>Missing links</h2>
        <p class="story-deck">Some criteria require a justification with a URL in order to be awarded points. How many projects are one URL away from a badge?</p>
      </div>
      <DataProvenance v-if="result" :timing="result.snapshot" />
    </header>
    <p v-if="busy" role="status">Reading the URL finding…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton native-type="button" data-testid="url-retry" @click="load">Retry finding</ElButton></div>

    <template v-if="result">
      <section class="url-opening" aria-label="Only the links remain">
        <p class="study-takeaway" data-testid="url-summary"><strong>{{ total.toLocaleString() }} assessments</strong> have only required URLs left before their next badge.</p>
        <p class="single-takeaway" data-testid="url-single"><strong>{{ single.toLocaleString() }}</strong> are missing a URL in just one answer.</p>
      </section>

      <figure class="url-checks" data-testid="url-checks">
        <figcaption>Each remaining answer <span>Recorded scoring checks</span></figcaption>
        <div class="check-path">
          <div class="check-node"><span class="check-mark" aria-hidden="true">✓</span><span>Marked <strong>Met</strong></span></div>
          <div class="check-node"><span class="check-mark" aria-hidden="true">✓</span><span>Justification present</span></div>
          <div class="check-node missing-node"><span class="missing-mark" aria-hidden="true">−</span><span>Required URL</span><code aria-label="URL missing">https://<span aria-hidden="true">········</span></code></div>
          <span class="score-arrow" aria-hidden="true">→</span>
          <div class="score-node"><span class="score-outline">100<span>%</span></span><span>Complete score</span></div>
        </div>
        <p>Adding suitable supporting URLs would complete these recorded badge scores.</p>
      </figure>

      <figure class="url-badges" aria-labelledby="url-badges-title">
        <figcaption class="study-section-heading"><h3 id="url-badges-title">Next badge</h3><span class="study-chart-count">{{ badges.every(badge => badge.total <= 100) ? 'One square = one assessment' : 'Squares: assessments · Bars: share missing one URL' }}</span></figcaption>
        <div class="badge-grid">
          <div v-for="badge in badges" :key="badge.level" class="badge-card" data-testid="url-badge-row" :data-level="badge.level">
            <div class="badge-heading"><h4>{{ badge.label }}</h4><strong>{{ badge.total.toLocaleString() }}</strong></div>
            <div v-if="badge.total && badge.total <= 100" class="assessment-dots" aria-hidden="true">
              <i v-for="index in badge.total" :key="index" data-testid="url-assessment-dot" :class="{ single: index <= badge.single }" />
            </div>
            <div v-else-if="badge.total" class="badge-proportion" aria-hidden="true"><i data-testid="url-badge-bar" :style="{ width: `${badge.single / badge.total * 100}%` }" /></div>
            <div v-else class="empty-dots" aria-hidden="true">—</div>
            <dl class="badge-counts"><div><dt><i class="legend-square single" aria-hidden="true" />One missing URL</dt><dd>{{ badge.single.toLocaleString() }}</dd></div><div><dt><i class="legend-square" aria-hidden="true" />Several missing URLs</dt><dd>{{ (badge.total - badge.single).toLocaleString() }}</dd></div></dl>
          </div>
        </div>
      </figure>

      <section class="url-explorer" aria-labelledby="url-ranking-title">
        <div class="ranking-heading"><h3 id="url-ranking-title">Most common missing links</h3><label>Next badge<FindingSelect id="url-level-select" label="Next badge" data-testid="url-level-select" v-model="level" :options="languageLevels" /></label></div>
        <p class="figure-note" data-testid="url-ranking-caption">In-progress assessments targeting {{ levelLabel(level) }} · Up to five criteria · An assessment may appear in several rows</p>
        <ol v-if="leadingRows.length" class="criterion-rows">
          <li v-for="row in leadingRows" :key="`${row.level}-${row.criterion}`" data-testid="url-criterion-row" :data-criterion="row.criterion">
            <div class="criterion-name"><span class="badge-label">{{ levelLabel(row.level) }}</span><i>{{ criterionLabel(row.criterion) }}</i><CriterionDetails :criterion="row.criterion" :level="row.level" /><a class="explore-link" data-testid="url-responses" aria-describedby="url-response-scope" :aria-label="`Explore responses for ${criterionLabel(row.criterion)} at ${levelLabel(row.level)}`" :href="sharedSearchHash(missingUrlResponseSearch(row.level, row.criterion))" @click.exact.prevent="emit('responses', missingUrlResponseSearch(row.level, row.criterion))">Explore responses →</a></div>
            <div class="criterion-count"><strong data-testid="url-criterion-count">{{ row.assessments.toLocaleString() }}</strong><span>assessments</span></div>
          </li>
        </ol>
        <p v-else-if="!result.missing_link_rankings" class="figure-note" data-testid="url-ranking-unavailable" role="status">Missing-link counts will be available after the findings refresh.</p>
        <p v-else class="figure-note" data-testid="url-empty" role="status">No in-progress assessments with missing required URLs</p>
        <p v-if="leadingRows.length" id="url-response-scope" class="figure-note" data-testid="url-response-scope">Each count and link includes Met responses with a justification of at least five characters and no URL, where the criterion requires a URL for Met.</p>
      </section>
      <p class="method-link"><a :href="`${projectRepositoryUrl}/blob/main/findings/missing-urls/README.md`" target="_blank" rel="noopener noreferrer">Methodology ↗</a></p>
    </template>
  </article>
</template>

<style scoped>
.missing-url-story { padding: var(--space-6); }
.url-introduction { align-items: center; margin-bottom: var(--space-6); }
.story-kicker { margin: 0 0 var(--space-3); color: var(--rr-accent); font: 600 .6875rem/1.5 var(--font-control); letter-spacing: .1em; text-transform: uppercase; }
h2 { margin: 0 0 var(--space-3); font: 400 clamp(2.5rem, 5vw, 3.5rem)/1.05 var(--font-serif); letter-spacing: -.025em; }
.story-deck { margin: 0; max-width: 52ch; font: var(--type-intro); color: var(--rr-muted); }
.url-opening { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); align-items: center; gap: var(--space-6); margin: var(--space-6) 0; }
.url-opening .study-takeaway { max-width: 32ch; margin: 0; }
.single-takeaway { margin: 0; padding-left: var(--space-5); border-left: 1px solid var(--rr-line-strong); font: var(--type-intro); color: var(--rr-muted); max-width: 23ch; }
.single-takeaway strong { display: block; color: var(--rr-accent); font: 400 3.5rem/1 var(--font-serif); margin-bottom: var(--space-2); font-variant-numeric: tabular-nums; }
.url-checks { margin: 0 0 var(--space-6); padding: var(--space-5); border: 1px solid var(--rr-line); background: var(--rr-blue-50); }
.url-checks figcaption { display: flex; justify-content: space-between; gap: var(--space-3); flex-wrap: wrap; font: var(--type-control); }
.url-checks figcaption span { color: var(--rr-muted); font: var(--type-caption); }
.check-path { display: grid; grid-template-columns: 1fr 1fr 1.5fr auto 1fr; align-items: center; gap: var(--space-4); padding: var(--space-5) 0; }
.check-node { display: flex; flex-direction: column; align-items: center; gap: var(--space-2); text-align: center; font: var(--type-control); }
.check-mark, .missing-mark { display: grid; place-items: center; width: 28px; height: 28px; border: 1px solid var(--rr-accent); border-radius: 50%; color: var(--rr-accent); font-size: 1rem; }
.missing-mark { border-style: dashed; color: var(--rr-muted); border-color: var(--rr-line-strong); }
.missing-node code { display: block; max-width: 100%; padding: var(--space-2) var(--space-3); color: var(--rr-muted); border: 1px dashed var(--rr-line-strong); background: var(--rr-surface); font-size: .8125rem; }
.missing-node code span { opacity: .5; }
.score-arrow { font-size: 1.5rem; color: var(--rr-muted); }
.score-node { display: flex; flex-direction: column; align-items: center; gap: var(--space-2); font: var(--type-caption); color: var(--rr-muted); text-align: center; }
.score-outline { display: grid; grid-auto-flow: column; align-items: baseline; padding: var(--space-3); border: 1px dashed var(--rr-line-strong); border-radius: 50%; font: 400 1.5rem/1.3 var(--font-serif); }
.score-outline span { font-size: .75rem; }
.url-checks > p { margin: 0; border-top: 1px solid var(--rr-line); padding-top: var(--space-3); font: var(--type-caption); color: var(--rr-muted); }
.url-badges { margin: 0; }
.badge-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-4); }
.badge-card { min-width: 0; padding: var(--space-4); border: 1px solid var(--rr-line); }
.badge-heading { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-3); }
h4 { margin: 0; font: 400 1.5rem/1.2 var(--font-serif); }
.badge-heading > strong { font: 500 1.5rem/1.2 var(--font-control); font-variant-numeric: tabular-nums; }
.assessment-dots { display: grid; grid-template-columns: repeat(10, 10px); gap: 5px; align-content: start; min-height: 40px; margin: var(--space-4) 0; }
.assessment-dots i, .legend-square { display: inline-block; width: 10px; height: 10px; background: var(--rr-surface); border: 1px solid var(--rr-line-strong); }
.assessment-dots .single, .legend-square.single { background: var(--rr-accent); border-color: var(--rr-accent); }
.empty-dots { min-height: 40px; margin: var(--space-4) 0; color: var(--rr-muted); }
.badge-proportion { height: 20px; margin: var(--space-4) 0; border: 1px solid var(--rr-line-strong); }
.badge-proportion i { display: block; height: 100%; background: var(--rr-accent); }
.badge-counts { display: grid; gap: var(--space-2); margin: 0; font: var(--type-caption); color: var(--rr-muted); }
.badge-counts > div { display: flex; justify-content: space-between; gap: var(--space-2); }
.badge-counts dt { display: flex; align-items: center; gap: var(--space-2); }
.badge-counts dd { margin: 0; color: var(--rr-ink); font-variant-numeric: tabular-nums; }
.legend-square { flex: 0 0 10px; }
.url-explorer { margin-top: var(--space-6); padding-top: var(--space-6); border-top: 1px solid var(--rr-line); }
.ranking-heading { display: flex; align-items: center; justify-content: space-between; gap: var(--space-4); flex-wrap: wrap; }
h3 { margin: 0; font: var(--type-heading); }
.ranking-heading label { display: flex; align-items: center; gap: var(--space-3); font: var(--type-caption); color: var(--rr-muted); }
.ranking-heading .finding-select { width: 9rem; }
.figure-note { margin: var(--space-3) 0; font: var(--type-caption); color: var(--rr-muted); }
.criterion-rows { list-style: none; padding: 0; margin: var(--space-4) 0; }
.criterion-rows > li { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: var(--space-4); padding: var(--space-4) 0; border-top: 1px solid var(--rr-line); }
.criterion-name { min-width: 0; }
.badge-label { display: inline-block; margin: 0 var(--space-3) var(--space-2) 0; padding: 2px 6px; color: var(--rr-muted); border: 1px solid var(--rr-line); font: var(--type-caption); }
.criterion-name > i { font: italic 1rem/1.5 var(--font-control); overflow-wrap: anywhere; }
.criterion-count { text-align: right; font-variant-numeric: tabular-nums; }
.criterion-count strong { display: block; font: 500 1.25rem/1.3 var(--font-control); }
.criterion-count > span { color: var(--rr-muted); font: var(--type-caption); }
.explore-link { display: inline-block; margin-top: var(--space-3); font: var(--type-control); }
.method-link { margin: var(--space-5) 0 0; font: var(--type-caption); }
@media (max-width: 850px) { .badge-grid { gap: var(--space-3); } .badge-card { padding: var(--space-3); } }
@media (max-width: 680px) {
  .url-opening { grid-template-columns: minmax(0, 1fr); gap: var(--space-4); }
  .single-takeaway { max-width: none; display: flex; align-items: center; gap: var(--space-4); }
  .single-takeaway strong { margin: 0; }
  .badge-grid { grid-template-columns: minmax(0, 1fr); }
  .badge-card { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--space-3) var(--space-5); padding: var(--space-4); }
  .badge-heading { grid-column: 1 / -1; }
  .assessment-dots, .empty-dots { margin: 0; }
  .badge-counts { align-self: start; }
  .check-path { grid-template-columns: 1fr 1fr; }
  .missing-node { grid-column: 1 / -1; border-top: 1px solid var(--rr-line); padding-top: var(--space-4); }
  .score-arrow { grid-column: 1 / -1; text-align: center; transform: rotate(90deg); }
  .score-node { grid-column: 1 / -1; }
}
@media (max-width: 480px) {
  .missing-url-story { padding: var(--space-4); }
  .url-checks { padding: var(--space-4); }
  .badge-card { grid-template-columns: minmax(0, 1fr); }
  .badge-heading { grid-column: auto; }
  .badge-counts { margin-top: var(--space-2); }
  .ranking-heading { align-items: flex-start; }
}
</style>
