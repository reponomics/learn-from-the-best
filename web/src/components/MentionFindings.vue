<script setup lang="ts">
import './finding-layout.css'
import './research-study.css'
import { ElButton, ElInput } from 'element-plus'
import FindingSelect from './FindingSelect.vue'
import { FINDING_TABLE_LIMITS } from '../finding-display'
import { FINDING_EVIDENCE_ENABLED } from '../finding-features'
import DataProvenance from './DataProvenance.vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import AssessmentLink from './AssessmentLink.vue'
import { computed, nextTick, ref } from 'vue'
import { safeHttpUrl } from '../findings'
import { downloadResearch } from '../coupling-findings'
import { mentionCsv, mentionParts, mentionRows, useMentionFindings } from '../mention-findings'
import type { MentionProject } from '../mention-findings-types'
const state = useMentionFindings()
const { selection, result, busy, error, selected, detail, detailBusy, detailError, responses, evidenceBusy, evidenceError, total, hasMore } = state
type CountBy = 'responses' | 'projects'
const metric = ref<CountBy>('responses'), query = ref(''), showAll = ref(false), detailElement = ref<HTMLElement>()
const metricLabels: Record<CountBy, string> = { responses: 'Responses from other projects', projects: 'Other project IDs' }
const comparisons = computed(() => detail.value?.comparisons.filter(row => row.scope === 'external') || [])
const externalResponses = computed(() => responses.value.filter(row => !row.self && row.project.id !== selected.value?.id))
const rows = computed(() => mentionRows(result.value?.projects || [], query.value, metric.value))
const visible = computed(() => showAll.value ? rows.value : rows.value.slice(0, FINDING_TABLE_LIMITS.mentions))
const bars = computed(() => rows.value.slice(0, FINDING_TABLE_LIMITS.mentions)), maximum = computed(() => Math.max(1, ...bars.value.map(row => row.counts[metric.value])))
let trigger: HTMLElement | null = null
async function inspect(project: MentionProject) { trigger = document.activeElement as HTMLElement; state.openProject(project); await nextTick(); detailElement.value?.focus() }
async function close() { state.closeProject(); await nextTick(); trigger?.focus() }
function download() { if (result.value) downloadResearch(mentionCsv(result.value, rows.value, metric.value, query.value), 'project-mentions.csv') }
function modeName(mode: string) { return ({ url: 'URL references', name: 'Name mentions', combined: 'URLs or names' } as Record<string, string>)[mode] || mode }
</script>

<template>
  <div class="research-study mention-findings">
    <header class="study-introduction finding-introduction"><div><h2>Which projects are mentioned by others?</h2><p>References from other project assessments to projects holding at least a Passing badge.</p></div><DataProvenance v-if="result" :timing="result.snapshot" /></header>
    <div class="research-controls"><label>Match evidence<FindingSelect v-model="selection.mode" class="mention-mode" data-testid="mention-mode" id="mention-mode" label="Match evidence" :options="[{ value: 'name', label: 'Name mentions' }, { value: 'url', label: 'Recorded project URLs' }, { value: 'combined', label: 'URLs or name mentions' }]" /></label><label>Count by<FindingSelect v-model="metric" class="mention-metric" data-testid="mention-metric" aria-describedby="mention-count-help" id="mention-metric" label="Count by" :options="[{ value: 'responses', label: 'Responses' }, { value: 'projects', label: 'Project IDs' }]" /></label><label>Find a project<ElInput aria-label="Find a project" v-model="query" type="search" placeholder="Project, repository, or ID" class="mention-query" data-testid="mention-query" /></label></div>
    <p id="mention-count-help" class="research-note mention-count-note" data-testid="mention-count-note"><template v-if="metric === 'projects'">Each other assessment ID counts once per mentioned project.</template><template v-else>Each response from another project counts once per mentioned project.</template></p>
    <p v-if="selection.mode !== 'url'" class="name-warning" data-testid="name-warning"><strong>Reading name mentions.</strong> Distinctive names such as Sigstore, Node.js and OpenSSL are useful signals. Broad labels such as Python or Linux can refer to a language or wider ecosystem. These are text matches.<template v-if="FINDING_EVIDENCE_ENABLED"> Inspect the highlighted explanations before attributing a reference to a specific implementation.</template></p>
    <p v-else class="research-note">URL references match the badge holder’s recorded repository, homepage, or assessment URL. Shared or generic URLs are excluded where identity is ambiguous. A URL match can still be a documentation citation rather than a claim of use or endorsement.</p>
    <p v-if="busy" role="status">Reading the mention analysis…</p><div v-if="error" role="alert">{{ error }} <ElButton data-testid="mention-retry" native-type="button" @click="state.loadSummary">Retry mention analysis</ElButton></div>
    <template v-if="result"><div class="research-summary"><p><strong>{{ result.population.responses.toLocaleString() }} nonblank responses</strong> searched for {{ result.population.badge_holders.toLocaleString() }} badge holders.</p><ElButton data-testid="mention-export" native-type="button" :disabled="!rows.length" @click="download">Download table</ElButton></div><p class="research-note">{{ result.population.matched_responses.toLocaleString() }} responses mention at least one other project under these filters. A response can mention several projects.</p>
      <figure v-if="bars.length" class="mention-bars study-figure" data-testid="mention-bars"><figcaption><strong>{{ metricLabels[metric] }}</strong> · leading {{ bars.length }} matching projects</figcaption><ol><li v-for="row in bars" :key="row.id"><ElButton link data-testid="mention-bar-select" native-type="button" :aria-label="`Inspect ${row.name || `Project ${row.id}`}: ${row.counts[metric]} ${metricLabels[metric].toLowerCase()}`" @click="inspect(row)"><span class="mention-bar-content"><span data-testid="mention-bar-label" class="bar-label">{{ row.name || `Project ${row.id}` }} <small>No. {{ row.id }}</small></span><span class="bar-track" aria-hidden="true"><span :style="{ width: `${100 * row.counts[metric] / maximum}%` }" /></span><strong data-testid="mention-bar-count">{{ row.counts[metric].toLocaleString() }}</strong></span></ElButton></li></ol><p>Bars start at zero; select a project to compare matching methods. The table provides both counts.</p></figure>
      <table v-if="visible.length" class="research-table mention-table" data-testid="mention-table"><caption>{{ rows.length.toLocaleString() }} matching projects; showing {{ visible.length }}. Ranked by {{ metricLabels[metric].toLowerCase() }}; ties share a rank.</caption><thead><tr><th scope="col">Project</th><th scope="col">Other responses</th><th scope="col">Other project IDs</th></tr></thead><tbody><tr data-testid="mention-row" v-for="project in visible" :key="project.id" :class="{ selected: project.id === selected?.id }"><th scope="row"><ElButton link native-type="button" class="mention-project" data-testid="mention-project" @click="inspect(project)">{{ project.display_rank }}. {{ project.name || `Project ${project.id}` }}</ElButton><span class="muted-line">{{ project.highest_badge }} · No. {{ project.id }}</span></th><td>{{ project.counts.responses.toLocaleString() }}</td><td>{{ project.counts.projects.toLocaleString() }}</td></tr></tbody></table>
      <div v-if="rows.length > FINDING_TABLE_LIMITS.mentions" class="research-more"><ElButton data-testid="mention-show-all" native-type="button" @click="showAll = !showAll">{{ showAll ? `Show first ${FINDING_TABLE_LIMITS.mentions}` : `Show all ${rows.length} projects` }}</ElButton></div><p v-if="!rows.length">No projects match these filters.</p>
    </template>
    <section v-if="selected" ref="detailElement" class="research-detail" data-testid="research-detail" tabindex="-1" aria-labelledby="mention-detail-heading"><header class="detail-heading"><h3 id="mention-detail-heading">{{ selected.name || `Project ${selected.id}` }} · No. {{ selected.id }}</h3><ElButton native-type="button" class="close-mention" data-testid="close-mention" @click="close">Close project</ElButton></header><p class="identity-links" data-testid="identity-links"><AssessmentLink :project-id="selected.id">View assessment ↗</AssessmentLink><a v-if="safeHttpUrl(selected.homepage_url)" :href="safeHttpUrl(selected.homepage_url)!" target="_blank" rel="noopener noreferrer">Recorded homepage ↗</a></p><p class="research-note">Name policy: {{ selected.name_policy.status }}. {{ selected.name_policy.reason }}<span v-if="selected.name_policy.aliases.length"> Matching labels: {{ selected.name_policy.aliases.join(', ') }}.</span></p>
      <p v-if="detailBusy" role="status">Opening the project comparison…</p><div v-if="detailError" role="alert">{{ detailError }} <ElButton data-testid="mention-detail-retry" native-type="button" @click="state.loadDetail">Retry project comparison</ElButton></div>
      <template v-if="detail"><table class="mention-comparisons" data-testid="mention-comparisons"><caption>Mentions from other projects by matching method</caption><thead><tr><th scope="col">Matching method</th><th scope="col">Other responses</th><th scope="col">Other project IDs</th></tr></thead><tbody><tr data-testid="mention-comparison-row" v-for="comparison in comparisons" :key="`${comparison.mode}-${comparison.scope}`"><th scope="row">{{ modeName(comparison.mode) }}</th><td>{{ comparison.counts.responses.toLocaleString() }}</td><td>{{ comparison.counts.projects.toLocaleString() }}</td></tr></tbody></table><AnimatedDisclosure v-if="FINDING_EVIDENCE_ENABLED && detail.sources.length" class="citing-projects" data-testid="citing-projects" label="Leading citing assessments"><ol><li v-for="source in detail.sources" :key="source.id"><AssessmentLink :project-id="source.id">{{ source.name || `Project ${source.id}` }}</AssessmentLink> · {{ source.responses.toLocaleString() }} responses</li></ol></AnimatedDisclosure></template>
      <section v-if="FINDING_EVIDENCE_ENABLED" class="research-evidence mention-evidence" data-testid="mention-evidence" aria-labelledby="mention-evidence-heading" :aria-busy="evidenceBusy"><div class="evidence-controls"><h4 id="mention-evidence-heading">Matching responses</h4><span>{{ modeName(selection.mode) }} · Other project assessments</span></div><p v-if="evidenceBusy && !externalResponses.length" role="status">Opening the responses…</p><div v-if="evidenceError" role="alert">{{ evidenceError }} <ElButton data-testid="mention-evidence-retry" native-type="button" @click="state.retryEvidence">Retry evidence</ElButton></div><p v-if="!evidenceBusy && !evidenceError" role="status">{{ total.toLocaleString() }} responses; showing {{ externalResponses.length.toLocaleString() }}</p><ol class="research-evidence-list" data-testid="research-evidence-list"><li data-testid="mention-evidence-entry" v-for="response in externalResponses" :key="response.id"><header><h5><AssessmentLink :project-id="response.project.id">{{ response.project.name || `Project ${response.project.id}` }}</AssessmentLink></h5><span class="project-reference">No. {{ response.project.id }} · Other assessment</span></header><p class="response-criterion">{{ response.criterion_label }} · {{ response.status }}</p><p class="answer-text" data-testid="answer-text"><template v-for="(part, index) in mentionParts(response.text, response.matches)" :key="index"><mark v-if="part.mark">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></p><p class="match-kinds" data-testid="match-kinds">Matched by: {{ [...new Set(response.matches.map(match => match.kind === 'url' ? 'URL reference' : 'name candidate'))].join(', ') }}.</p><AssessmentLink data-testid="mention-response-link" :project-id="response.project.id" :criterion="response.criterion_id" :level="response.level">View response ↗</AssessmentLink><p v-if="response.project.project_entry_attribution" class="research-note">{{ response.project.project_entry_attribution }} · {{ response.project.project_entry_license }}</p></li></ol><div v-if="hasMore" class="research-more"><ElButton data-testid="mention-evidence-more" native-type="button" :disabled="evidenceBusy" @click="state.more">{{ evidenceBusy ? 'Loading responses…' : 'Load more responses' }}</ElButton></div><p class="research-note">Highlights mark literal matches in the original explanation.</p></section>
    </section>
    <AnimatedDisclosure class="research-method" label="How to read this analysis">
      <p>Targets are assessments with a Metal score of at least Passing. Mentions are counted in nonblank criterion explanations from other assessment IDs. Each assessment–criterion explanation is one response; repeated mentions within it count once toward response frequency.</p>
      <p>URL matching uses recorded project URLs and excludes shared URLs and hosting-account roots. Name matching uses bounded matches outside URLs, with documented aliases; unreviewed short, generic, and duplicate names are excluded.</p>
      <p>Project counts group matching responses by their source assessment ID, counting each source once per mentioned project.</p>
    </AnimatedDisclosure>
  </div>
</template>

<style scoped>
.name-warning { border-left: 3px solid var(--rr-accent); padding: var(--space-3) var(--space-4); background: var(--rr-blue-50); font: var(--type-helper); }
.mention-bars ol { list-style: none; padding: 0; margin: var(--space-4) 0; }
.mention-bars li { border-top: 1px solid var(--rr-line); padding: var(--space-3) 0; }
.mention-bar-content { display: grid; grid-template-columns: minmax(10rem, 1fr) 2fr 4.5rem; gap: var(--space-5); align-items: center; width: 100%; }
.mention-bars button { width: 100%; padding: 0; border: 0; background: none; text-align: left; font: var(--type-label); }
.mention-bars :deep(.el-button > span) { width: 100%; }
.bar-label { overflow-wrap: anywhere; }
.bar-label small { display: block; font: var(--type-caption); color: var(--rr-muted); }
.bar-track { display: block; background: var(--rr-line); height: .5rem; }
.bar-track > span { display: block; height: 100%; background: var(--rr-chart-primary); transition: width .2s; }
.mention-bars strong:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.mention-bars > p { margin-bottom: 0; color: var(--rr-muted); font: var(--type-caption); }
.identity-links { display: flex; flex-wrap: wrap; gap: var(--space-3); font: var(--type-caption); }
.mention-comparisons { width: 100%; border-collapse: collapse; margin: var(--space-4) 0; table-layout: fixed; font-variant-numeric: tabular-nums; }
.mention-comparisons caption { text-align: left; margin-bottom: var(--space-3); font: var(--type-caption); }
.mention-comparisons thead { background: var(--rr-blue-50); }
.mention-comparisons td, .mention-comparisons th { border-bottom: 1px solid var(--rr-line); padding: var(--space-3); text-align: right; font: var(--type-caption); }
.mention-comparisons th:first-child { width: 40%; text-align: left; }
.citing-projects :deep(summary) { cursor: pointer; font: var(--type-control); }
.response-criterion, .match-kinds { font: var(--type-caption); overflow-wrap: anywhere; }
.match-kinds { color: var(--rr-muted); }
@media (max-width: 600px) {
  .mention-bar-content { grid-template-columns: 1fr 4rem; gap: var(--space-2) var(--space-4); }
  .bar-label { grid-column: 1 / 3; }
  .bar-track { grid-column: 1; }
  .mention-comparisons td, .mention-comparisons th { padding: var(--space-3) var(--space-2); font-size: .75rem; }
}
@media (prefers-reduced-motion: reduce) { .bar-track > span { transition: none; } }
</style>
