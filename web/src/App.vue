<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElButton, ElDialog, ElSwitch, type ButtonInstance } from 'element-plus'
import SearchBar from './components/SearchBar.vue'
import FilterPanel from './components/FilterPanel.vue'
import ResponseCard from './components/ResponseCard.vue'
import ProjectCard from './components/ProjectCard.vue'
import WorkspaceTabs from './components/WorkspaceTabs.vue'
import FindingsWorkspace from './components/FindingsWorkspace.vue'
import DataProvenance from './components/DataProvenance.vue'
import ShareSearch from './components/ShareSearch.vue'
import { timestampLabel, timestampValue, type AnalysisTiming } from './provenance'
import type { FindingPage } from './findings-types'
import { useSearch } from './useSearch'
import { useExplorer } from './useExplorer'
import { useSearchSharing } from './useSearchSharing'
import { projectResults } from './search'
import { request } from './api'
import { projectMethodologyUrl, projectRepositoryUrl } from './project-links'
import { responseGroupFromHash, responseGroupHash, type ResponseGroup } from './response-selection'
import { languageResponseFromFilters, languageResponseFromHash, languageResponseHash, type LanguageResponseSelection } from './language-response-selection'
const explorer = useExplorer()
const { filters, input, target, selection } = explorer
const sharing = useSearchSharing(selection, explorer.restore)
if (!sharing.restoreLocation()) {
  const initialResponseGroup = responseGroupFromHash(window.location.hash)
  const initialLanguageSelection = languageResponseFromHash(window.location.hash)
  if (initialResponseGroup) explorer.openResponseGroup(initialResponseGroup)
  else if (initialLanguageSelection) explorer.openLanguageResponses(initialLanguageSelection)
}
const languageSelection = computed(() => languageResponseFromFilters(filters.value))
const responseHash = computed(() => {
  if (sharing.enabled.value) return sharing.hash.value
  if (filters.value.responseGroup) return responseGroupHash(filters.value.responseGroup)
  return languageSelection.value ? languageResponseHash(languageSelection.value) : '#responses'
})
const { rows, projects, busy, total, projectsTotal, error, countError, hasMore, displayed, pending, more, canRetry, retry, retryCount } = useSearch(selection, computed(() => !sharing.importError.value))
const about = ref(false)
const aboutLauncher = ref<ButtonInstance>()
function studyFromLocation(): FindingPage | undefined {
  const routes: Record<string, FindingPage> = { '#findings': 'overview', '#findings/overview': 'overview', '#findings/requirements': 'requirements', '#findings/languages': 'languages', '#findings/mappings': 'mappings', '#findings/coupling': 'coupling', '#findings/mentions': 'mentions', '#findings/missing-urls': 'missing-urls' }
  return routes[window.location.hash]
}
function isFindingsLink() { return Boolean(studyFromLocation()) }
const activeView = ref<'responses' | 'findings'>(isFindingsLink() ? 'findings' : 'responses')
const selectedStudy = ref<FindingPage>(studyFromLocation() || 'overview')
const findingsVisited = ref(activeView.value === 'findings')
function syncView() {
  sharing.cancel()
  activeView.value = isFindingsLink() ? 'findings' : 'responses'
  if (activeView.value === 'findings') {
    sharing.importError.value = ''
    findingsVisited.value = true
    selectedStudy.value = studyFromLocation() || 'overview'
    void nextTick(() => {
      document.getElementById('selected-study')?.focus({ preventScroll: true })
      document.getElementById('workspace')?.scrollIntoView?.({ block: 'start' })
    })
  } else syncResponseLocation()
}
function syncResponseLocation() {
  if (sharing.restoreLocation()) return
  const group = responseGroupFromHash(window.location.hash)
  const language = languageResponseFromHash(window.location.hash)
  if (group) {
    if (responseGroupHash(group) !== (filters.value.responseGroup && responseGroupHash(filters.value.responseGroup))) explorer.openResponseGroup(group)
  } else if (language) syncLanguageLocation(language)
  else if (filters.value.responseGroup) explorer.remove('responseGroup')
  else if (languageSelection.value) {
    explorer.remove('languages'); explorer.remove('metal')
  }
}
function syncLanguageLocation(language: LanguageResponseSelection) {
  const current = languageSelection.value
  if (filters.value.responseGroup || !current || languageResponseHash(language) !== languageResponseHash(current)) explorer.openLanguageResponses(language)
}
function updateLocation() {
  const studyHash = selectedStudy.value === 'overview' ? '#findings' : `#findings/${selectedStudy.value}`
  const hash = activeView.value === 'responses' ? responseHash.value : studyHash
  if (hash && window.location.hash !== hash) window.history.pushState(null, '', hash)
}
function chooseView(view: 'responses' | 'findings') {
  if (activeView.value === 'responses' && sharing.enabled.value) sharing.replace()
  activeView.value = view
  if (view === 'findings') findingsVisited.value = true
  updateLocation()
}
function chooseStudy(study: FindingPage) { selectedStudy.value = study; updateLocation() }
function openResponses(group: ResponseGroup) {
  sharing.importError.value = ''
  explorer.openResponseGroup(group)
  showResponses()
}
function openLanguageResponses(value: LanguageResponseSelection) {
  sharing.importError.value = ''
  explorer.openLanguageResponses(value)
  showResponses()
}
function showResponses() {
  chooseView('responses')
  void nextTick(() => {
    document.getElementById('workspace')?.focus({ preventScroll: true })
    document.getElementById('workspace')?.scrollIntoView?.({ block: 'start' })
  })
}
watch(responseHash, hash => {
  if (activeView.value !== 'responses') return
  if (sharing.enabled.value) sharing.schedule()
  else if (window.location.hash !== hash) window.history.replaceState(null, '', hash)
}, { immediate: sharing.enabled.value })
function startNewSearch() {
  explorer.reset()
  sharing.importError.value = ''
  sharing.replace()
}
function focusWorkspace() { document.getElementById('workspace')?.focus() }
onMounted(() => { window.addEventListener('hashchange', syncView); window.addEventListener('popstate', syncView) })
onBeforeUnmount(() => { window.removeEventListener('hashchange', syncView); window.removeEventListener('popstate', syncView) })
const datasetTiming = ref<AnalysisTiming>({})
const datasetRequest = new AbortController()
const retrievalLabel = computed(() => {
  const completed = datasetTiming.value.acquisition_completed_at ?? datasetTiming.value.acquired_at
  return timestampValue(completed) ? `Data retrieved ${timestampLabel(completed)}` : 'Retrieval time not recorded'
})
onMounted(async () => {
  try {
    datasetTiming.value = await request<AnalysisTiming>('/api/dataset', datasetRequest.signal)
  } catch {
    // Provenance can be unavailable for a legacy index without blocking search.
  }
})
onBeforeUnmount(() => datasetRequest.abort())
const displayedProjects = computed(() => displayed.value ? projectResults(displayed.value.filters) : false)
const shown = computed(() => displayedProjects.value ? projects.value.length : rows.value.length)
const unit = computed(() => {
  const noun = displayedProjects.value ? 'project' : 'response'
  return (total.value ?? shown.value) === 1 ? noun : `${noun}s`
})
const hasResults = computed(() => shown.value > 0)
function groupHeading(index: number): string {
  if (displayed.value?.filters.projects.length !== 1) return ''
  const current = rows.value[index], previous = rows.value[index - 1]
  if (!current || (previous?.track === current.track && previous?.level === current.level)) return ''
  return `${current.track_label || current.track} · ${current.level_label || 'Other criteria'}`
}
</script>
<template>
  <a class="skip-link" href="#workspace" @click.prevent="focusWorkspace">Skip to the data</a>
  <main class="explorer" :class="{ 'has-results': displayed }">
    <header class="masthead">
      <div class="publication-line"><a href="https://reponomics.org" target="_blank" rel="noopener noreferrer">Reponomics</a><span>Open source data</span><a class="publication-source" :href="projectRepositoryUrl" target="_blank" rel="noopener noreferrer">Source &amp; methods ↗</a></div>
      <div class="masthead-body">
        <h1 data-testid="app-title" class="brand-title">Learn from <br>the <em>BEST</em><span class="brand-period">.</span></h1>
        <div class="masthead-context"><p class="eyebrow">A public resource for open source</p><p class="lede">What can we learn from the way projects work?</p><p class="masthead-description">Explore the OpenSSF Best Practices assessments, from individual responses to patterns across projects.</p></div>
      </div>
    </header>
    <WorkspaceTabs id="workspace" tabindex="-1" :model-value="activeView" @update:model-value="chooseView">
      <template #actions><ElButton text ref="aboutLauncher" data-testid="about-open" class="about-launcher" aria-haspopup="dialog" :aria-expanded="about" @click="about = true">About the data</ElButton></template>
      <template #responses>
    <div data-testid="panel-responses" class="workspace-panel">
    <section class="workspace-toolbar" aria-label="Search and filters">
      <div class="search-primary">
      <div class="search-introduction"><div><p class="eyebrow">The assessment archive</p><h2>Explore the responses</h2></div><p>Search what projects say about their practices.<br>Refine by badge, language, criterion, and more.</p></div>
      <SearchBar :model-value="input" :target="target" :disabled="filters.includeEmpty" @update:model-value="explorer.changeInput" @choose="explorer.choose" />
      <div v-if="target === 'responses' && !filters.includeEmpty" class="search-examples" aria-label="Example searches"><span>Try a topic</span><ElButton v-for="topic in ['code review', 'security', 'documentation']" :key="topic" :data-testid="`search-topic-${topic.replace(' ', '-')}`" text @click="explorer.changeInput(topic)">{{ topic }}</ElButton></div>
      </div>
      <FilterPanel :filters="filters" @update:filters="explorer.updateFilters" @clear-filters="explorer.clearFilters">
        <template #controls>
          <ElSwitch data-testid="justification-toggle" :model-value="!filters.includeEmpty" :active-text="filters.includeEmpty ? 'All responses' : 'Justifications'" aria-label="Only responses with justifications" @update:model-value="explorer.updateFilters({ ...filters, includeEmpty: !$event })" />
        </template>
      </FilterPanel>
      <ShareSearch v-if="sharing.enabled.value" :link="sharing.link.value" :problem="sharing.importError.value ? '' : sharing.problem.value" :disabled="Boolean(sharing.importError.value || busy || pending || error || !displayed)" />
    </section>
    <section data-testid="search-results" class="results-region" aria-label="Search results" :aria-busy="busy">
      <div v-if="sharing.importError.value" data-testid="shared-search-error" role="alert" class="message">This search link could not be opened: {{ sharing.importError.value }} <ElButton text type="primary" @click="startNewSearch">Start a new search</ElButton></div>
      <div v-if="displayed || busy" class="results-heading" data-testid="results-heading">
        <div data-testid="results-summary" class="results-summary" role="status" aria-live="polite" :aria-busy="busy || Boolean(displayed && total === null && !countError)">
          <h2 v-if="displayed && total !== null">{{ total.toLocaleString() }} {{ unit }}<span v-if="!displayedProjects && projectsTotal !== null" data-testid="results-project-count"><span aria-hidden="true">{{ ' | ' }}</span>{{ projectsTotal.toLocaleString() }} {{ projectsTotal === 1 ? 'project' : 'projects' }}</span><span v-if="displayedProjects && displayed.filters.conditions.length"> matching every condition</span></h2>
          <h2 v-else-if="!displayed">Searching assessments</h2>
          <span v-if="busy || pending && displayed && !error" class="activity" data-testid="results-activity">Updating results…</span>
          <span v-else-if="displayed && total === null && !countError" class="activity" data-testid="results-activity">Counting...</span>
        </div>
      </div>
      <div v-if="busy && !hasResults" data-testid="results-loading" class="rr-shuffle" aria-hidden="true"><span class="rr-deck"><i></i><i></i><i></i><i></i></span><p class="rr-shuffle-label">Searching the catalogue…</p></div>
      <div v-if="error" data-testid="results-error" role="alert" class="message">{{ error }}<span v-if="hasResults"> Previous results remain below.</span><ElButton v-if="canRetry" data-testid="results-retry" text type="primary" size="small" @click="retry">Retry search</ElButton></div>
      <div v-if="countError" data-testid="results-count-error" class="message">The full count could not load. <ElButton data-testid="results-retry-count" text type="primary" size="small" @click="retryCount">Retry count</ElButton></div>
      <div v-if="displayed && !hasResults && !busy" data-testid="results-empty" class="empty-state"><h3>No matches for these filters.</h3><p>Try a shorter phrase or remove a filter.</p><ElButton data-testid="results-reset" plain type="primary" @click="explorer.reset">Reset search</ElButton></div>
      <div v-if="displayedProjects" class="result-list">
        <ProjectCard v-for="project in projects" :key="project.id" :project="project" :conditions="displayed?.filters.conditions || []" @project="explorer.browse" @criterion="explorer.filterCriterion" />
      </div>
      <div v-else class="result-list">
        <template v-for="(row, index) in rows" :key="`${row.project_id}:${row.criterion}`">
          <h3 v-if="groupHeading(index)" data-testid="response-group-heading" class="group-heading">{{ groupHeading(index) }}</h3>
          <ResponseCard :row="row" :query="displayed?.query || ''" @project="explorer.filterProject" @criterion="explorer.filterCriterion" />
        </template>
      </div>
      <div v-if="hasMore" class="more"><ElButton data-testid="results-load-more" plain type="primary" :loading="busy" :disabled="busy || pending" @click="more">Load more</ElButton></div>
    </section>
    </div>
      </template>
      <template #findings>
    <div data-testid="panel-findings" class="workspace-panel">
      <FindingsWorkspace v-if="findingsVisited" :study="selectedStudy" @select="chooseStudy" @responses="openResponses" @language-responses="openLanguageResponses" />
    </div>
      </template>
    </WorkspaceTabs>
    <footer data-testid="data-attribution" class="data-credit" aria-label="Licensing and attribution">
      <div class="footer-introduction"><span class="footer-title">Learn from the BEST.</span><p class="independence">An <strong>independent community project</strong>, built by <a href="https://reponomics.org" target="_blank" rel="noopener noreferrer">Reponomics</a>. No affiliation with or endorsement by OpenSSF or the Best Practices contributors.</p></div>
      <p><span v-if="activeView === 'responses'" data-testid="search-retrieval">{{ retrievalLabel }} · </span><a href="/licenses/CDLA-Permissive-2.0/LICENSE.txt" target="_blank" rel="noopener noreferrer">CDLA-Permissive-2.0</a>; older content: <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener noreferrer">CC BY 3.0</a> or later, as applicable</p>
      <p>Source: <a href="https://www.bestpractices.dev/" target="_blank" rel="noopener noreferrer">OpenSSF Best Practices badge contributors</a>.</p>
      <p>Application: <a data-testid="footer-app-license" :href="`${projectRepositoryUrl}/blob/main/LICENSE`" target="_blank" rel="noopener noreferrer">MIT License</a> · Copyright (c) 2026 Reponomics</p>
    </footer>
    <ElDialog @closed="aboutLauncher?.ref?.focus()" data-testid="about-dialog" v-model="about" title="About the data" class="about-dialog" header-class="about-header" body-class="about-body" width="min(700px, calc(100vw - 32px))" align-center append-to-body destroy-on-close>
      <p class="about-lede">Explore what open source projects report about the way they build, maintain, and secure their software.</p>
      <section class="about-section">
        <h3>A public archive and research collection</h3>
        <p>We retrieve assessments from the OpenSSF Best Practices badge public API and make them searchable, alongside studies of patterns across the dataset. This is an independent community project by Reponomics, with no affiliation with or endorsement by OpenSSF or the Best Practices contributors.</p>
      </section>
      <section class="about-section about-context">
        <h3>Read patterns in context</h3>
        <p>We aim to refresh the dataset daily, on a best-effort basis. Captured responses can differ from the latest submissions at bestpractices.dev. The retrieval times below describe the data available here.</p>
        <p>These records should not be used to judge the security posture or overall quality of individual projects or authors. We encourage questions about broader trends and design the analyses to avoid disproportionate attention to perceived positive or negative qualities of individual projects.</p>
      </section>
      <section class="about-section">
        <h3>Open methods, shared questions</h3>
        <p>Explore our <a :href="projectMethodologyUrl" target="_blank" rel="noopener noreferrer">methodology</a> and <a :href="projectRepositoryUrl" target="_blank" rel="noopener noreferrer">source code</a>, or <a :href="`${projectRepositoryUrl}/issues`" target="_blank" rel="noopener noreferrer">suggest a research question</a>. Contributions and discoveries are welcome.</p>
        <p>We are grateful to the OpenSSF Best Practices badge contributors for making their data available for reuse. Licensing and attribution are recorded below.</p>
      </section>

      <div class="about-details" data-testid="about-details">
        <section aria-labelledby="about-retrieval-heading">
          <h3 id="about-retrieval-heading">Retrieval</h3>
          <DataProvenance :timing="datasetTiming" :analysis="false" />
        </section>
        <div class="about-licenses">
          <p><a data-testid="about-app-license" :href="`${projectRepositoryUrl}/blob/main/LICENSE`" target="_blank" rel="noopener noreferrer">MIT License</a><br>Copyright (c) 2026 Reponomics</p>
          <p>Data: <a href="https://www.bestpractices.dev/" target="_blank" rel="noopener noreferrer">OpenSSF Best Practices badge contributors</a>.<br><a href="/licenses/CDLA-Permissive-2.0/LICENSE.txt" target="_blank" rel="noopener noreferrer">CDLA-Permissive-2.0</a>; older content: <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener noreferrer">CC BY 3.0</a> or later, as applicable.</p>
          <p>Criterion wording: <a href="/licenses/best-practices/LICENSE.txt" target="_blank" rel="noopener noreferrer">MIT license</a>.</p>
        </div>
      </div>
    </ElDialog>
  </main>
</template>
