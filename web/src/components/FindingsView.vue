<script setup lang="ts">
import { criterionDescription } from '../criterion-rules'
import './finding-layout.css'
import { computed } from 'vue'
import { ElButton } from 'element-plus'
import { criterionLabel } from '../findings'
import { focusRow, share, topRows, useRequirementStory } from '../requirement-story'
import { projectRepositoryUrl } from '../project-links'
import type { Selection } from '../types'
import { requirementResponseSearch } from '../finding-response-search'
import { sharedSearchHash } from '../search-sharing'
import { requirementSeries } from '../requirement-series'
import type { FindingsResult, HurdleStudy } from '../findings-types'
import DataProvenance from './DataProvenance.vue'
import RequirementExplorer from './RequirementExplorer.vue'
import FindingShareRows from './FindingShareRows.vue'

const props = withDefaults(defineProps<{ study?: HurdleStudy }>(), { study: 'requirements' })
const series = requirementSeries[props.study]
const focusTitle = props.study === 'baseline-requirements' ? criterionLabel(series.focusCriterion) : series.focusLabel
const focusName = props.study === 'baseline-requirements' ? focusTitle : series.focusLabel.toLowerCase()
const focusLevel = series.levels.find(level => level.value === series.focusLevel)!.label
const sectionId = (name: string) => `${props.study}-${name}`
const emit = defineEmits<{ responses: [Selection] }>()
const { story, busy, error, load } = useRequirementStory(props.study)
const focus = computed(() => story.value ? focusRow(story.value.focused, series.focusCriterion) : undefined)
const total = computed(() => story.value?.focused.cohort.denominator ?? 0)
const focusShare = computed(() => focus.value ? share(focus.value.projects, total.value) : null)
const dotColumns = computed(() => Math.ceil(Math.sqrt(total.value)))
const levelLabel = (level: string) => series.levels.find(item => item.value === level)?.label
function percent(value: number | null) { return value === null ? '—' : `${value.toFixed(1)}%` }
function badgeRows(result: FindingsResult) {
  return topRows(result).map(row => ({ id: row.criterion, label: criterionLabel(row.criterion), count: row.projects, total: result.cohort.denominator }))
}
const widerRows = computed(() => (story.value?.wider ?? []).map(cohort => ({
  id: String(cohort.cohort.value), label: cohort.cohort.value === 1 ? '1 criterion left' : `1–${cohort.cohort.value} criteria left`,
  count: focusRow(cohort, series.focusCriterion)?.projects ?? null, total: cohort.cohort.denominator,
})))
const responseSearch = computed(() => story.value?.focused.cohort.criteria_count
  ? requirementResponseSearch(story.value.focused.cohort, series.focusCriterion) : null)
</script>

<template>
  <article class="requirement-story" data-testid="requirement-story">
    <header class="story-introduction finding-introduction">
      <div>
        <p class="story-kicker">{{ study === 'requirements' ? '01' : '02' }} / Progress</p>
        <h2>The last hurdle</h2>
        <p class="story-subtitle">{{ series.subtitle }}</p>
        <p class="story-deck">When a project has just one requirement left before its next badge, what is it?</p>
      </div>
      <DataProvenance v-if="story" :timing="story.focused.snapshot" />
    </header>

    <p v-if="busy" role="status" class="story-status">Reading the findings…</p>
    <div v-if="error" role="alert" class="message">{{ error }} <ElButton @click="load">Retry finding</ElButton></div>

    <template v-if="story">
      <section class="badge-section" :aria-labelledby="sectionId('badges-title')">
        <header class="study-section-heading"><h3 :id="sectionId('badges-title')">One criterion away from a badge</h3><p>Most common remaining criteria</p></header>
        <div class="badge-comparison" data-testid="badge-comparison">
          <figure v-for="cohort in story.levels" :key="cohort.cohort.level" class="badge-figure">
            <figcaption><strong>{{ levelLabel(cohort.cohort.level) }}</strong><span class="study-chart-count">{{ cohort.cohort.denominator.toLocaleString() }} projects</span></figcaption>
            <FindingShareRows v-if="cohort.cohort.denominator" :rows="badgeRows(cohort)" criteria remaining />
            <p v-else class="figure-note">No projects in this group.</p>
          </figure>
        </div>
      </section>

      <section v-if="focus && total" class="story-section story-opening" :aria-labelledby="sectionId('continuity-title')">
        <div class="opening-copy">
          <h3 :id="sectionId('continuity-title')">{{ focusLevel }} · <i>{{ focusName }}</i></h3>
          <p class="study-takeaway"><strong>{{ focus.projects.toLocaleString() }} of {{ total.toLocaleString() }}</strong> projects one criterion away from {{ focusLevel }} have <i>{{ focusName }}</i> left.</p>
        </div>
        <figure class="continuity-figure" data-testid="continuity-figure">
          <div class="figure-stat">{{ percent(focusShare) }}</div>
          <svg v-if="total <= 400" class="assessment-grid" :viewBox="`0 0 ${dotColumns * 10} ${Math.ceil(total / dotColumns) * 10}`" aria-hidden="true" focusable="false">
            <rect v-for="index in total" :key="index" :x="((index - 1) % dotColumns) * 10 + 1" :y="Math.floor((index - 1) / dotColumns) * 10 + 1" width="7" height="7" rx="1" :class="index <= focus.projects ? 'continuity-unit' : 'other-unit'" />
          </svg>
          <div v-else class="continuity-proportion" aria-hidden="true"><i :style="{ width: `${focusShare}%` }" /></div>
          <figcaption>
            <span><i class="legend-unit continuity-unit" aria-hidden="true" /><span>{{ focus.projects.toLocaleString() }} <i>{{ focusName }}</i></span></span>
            <span><i class="legend-unit other-unit" aria-hidden="true" />{{ (total - focus.projects).toLocaleString() }} another criterion</span>
          </figcaption>
        </figure>
        <div class="continuity-definition">
          <blockquote>{{ criterionDescription(focus.description, focus.rules) }}</blockquote>
          <a v-if="responseSearch && focus.projects" :href="sharedSearchHash(responseSearch)" data-testid="continuity-responses" @click.exact.prevent="emit('responses', responseSearch)">View these responses →</a>
        </div>
      </section>
      <p v-else class="story-status" data-testid="story-empty">{{ total ? `${focusTitle} is not listed in this publication.` : `No projects are exactly one requirement short of ${focusLevel} in this snapshot.` }}</p>

      <section v-if="focus && total" class="story-section" :aria-labelledby="sectionId('wider-title')">
        <header class="study-section-heading"><h3 :id="sectionId('wider-title')"><i>{{ focusTitle }}</i> across {{ focusLevel }} candidates</h3></header>
        <figure class="threshold-figure" data-testid="threshold-figure" :aria-labelledby="sectionId('wider-title')">
          <figcaption class="threshold-columns"><span>Before {{ focusLevel }}</span><span><i>{{ focusTitle }}</i> remaining</span><span>Projects</span></figcaption>
          <FindingShareRows :rows="widerRows" aligned remaining />
        </figure>
      </section>

      <section class="story-section" data-testid="story-explorer" aria-label="Explore the data">
        <RequirementExplorer :key="story.focused.snapshot.generation" :snapshot="story.focused.snapshot" :study="study" @responses="emit('responses', $event)" />
      </section>
      <p class="method-link"><a :href="`${projectRepositoryUrl}/blob/main/findings/${study}/README.md`" target="_blank" rel="noopener noreferrer">Methodology ↗</a></p>
    </template>
  </article>
</template>

<style scoped>
.requirement-story { padding: var(--space-6); }
.story-introduction { align-items: center; margin-bottom: var(--space-6); }
.story-kicker { margin: 0 0 var(--space-3); color: var(--rr-accent); font: 600 .6875rem/1.5 var(--font-control); letter-spacing: .1em; text-transform: uppercase; }
h2 { margin: 0 0 var(--space-3); font: 400 clamp(2.5rem, 5vw, 3.5rem)/1.05 var(--font-serif); letter-spacing: -.025em; }
.story-subtitle { margin: 0 0 var(--space-4); font: var(--type-heading); color: var(--rr-accent); }
.story-deck { margin: 0; max-width: 52ch; font: var(--type-intro); color: var(--rr-muted); }
p { max-width: 65ch; }
.story-opening { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); grid-template-areas: 'statement figure' 'definition figure'; gap: var(--space-5) var(--space-6); align-items: center; }
.opening-copy { grid-area: statement; }
.opening-copy > h3 { margin: 0 0 var(--space-4); font: var(--type-heading); }
.opening-copy > p { max-width: 30ch; }
.continuity-definition { grid-area: definition; }
.continuity-definition blockquote { margin: 0 0 var(--space-5); padding-left: var(--space-4); border-left: 2px solid var(--rr-line-strong); font: var(--type-body); color: var(--rr-muted); }
.continuity-definition > a { font: var(--type-control); }
.continuity-figure { grid-area: figure; margin: 0; padding: var(--space-5); background: var(--rr-blue-50); border: 1px solid var(--rr-line); text-align: center; }
.figure-stat { margin-bottom: var(--space-4); font: 600 2rem/1 var(--font-control); letter-spacing: -.035em; color: var(--rr-blue-800); font-variant-numeric: tabular-nums; }
.assessment-grid { display: block; width: min(100%, 13rem); height: auto; margin: 0 auto var(--space-4); }
.continuity-unit { fill: var(--rr-accent); background: var(--rr-accent); stroke: var(--rr-accent); }
.other-unit { fill: var(--rr-surface); background: var(--rr-surface); stroke: var(--rr-line-strong); stroke-width: .7; }
.continuity-figure figcaption { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--space-1) var(--space-4); font: var(--type-control); color: var(--rr-muted); }
.continuity-figure figcaption > span { display: inline-flex; align-items: center; gap: var(--space-2); }
.legend-unit { display: inline-block; width: 9px; height: 9px; border: 1px solid var(--rr-line-strong); }
.continuity-proportion { height: 40px; border: 1px solid var(--rr-line-strong); margin-bottom: var(--space-4); background: var(--rr-surface); }
.continuity-proportion i { display: block; height: 100%; background: var(--rr-accent); }
.story-section { padding-top: var(--space-6); margin-top: var(--space-6); border-top: 1px solid var(--rr-line); }
.threshold-figure { margin: 0; min-width: 0; }
.threshold-columns { display: grid; grid-template-columns: 11rem minmax(0, 1fr) 7.5rem; gap: var(--space-4); font: var(--type-control); color: var(--rr-muted); margin-bottom: var(--space-4); padding-bottom: var(--space-2); border-bottom: 1px solid var(--rr-line); }
.threshold-columns > :last-child { text-align: right; }
.figure-note { color: var(--rr-muted); font: var(--type-caption); max-width: none; margin: var(--space-3) 0 0; }
.badge-comparison { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-5); }
.badge-figure { margin: 0; padding: var(--space-4); background: var(--rr-blue-50); border-top: 2px solid var(--rr-line-strong); }
.badge-figure figcaption { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-1) var(--space-3); padding-bottom: var(--space-4); margin-bottom: var(--space-4); border-bottom: 1px solid var(--rr-line); }
.badge-figure figcaption strong { font: 400 1.5rem/1.2 var(--font-serif); }
.method-link { margin: var(--space-5) 0 0; font: var(--type-caption); }
.story-status { margin: var(--space-5) 0; }
@media (max-width: 850px) { .badge-comparison { gap: var(--space-3); } .badge-figure { padding: var(--space-3); } }
@media (min-width: 681px) and (max-width: 850px) { .badge-figure figcaption { flex-direction: column; align-items: flex-start; } }
@media (max-width: 680px) {
  .story-opening { grid-template-columns: minmax(0, 1fr); grid-template-areas: 'statement' 'figure' 'definition'; }
  .continuity-figure { max-width: 26rem; width: 100%; justify-self: center; }
  .badge-comparison { grid-template-columns: minmax(0, 1fr); gap: var(--space-4); }
  .threshold-columns { display: none; }
}
@media (max-width: 480px) { .requirement-story { padding: var(--space-4); } }
</style>
