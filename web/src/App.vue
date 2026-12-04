<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import SearchBar from './components/SearchBar.vue'
import FilterPanel from './components/FilterPanel.vue'
import ResponseCard from './components/ResponseCard.vue'
import ProjectCard from './components/ProjectCard.vue'
import WorkspaceTabs from './components/WorkspaceTabs.vue'
import FindingsWorkspace from './components/FindingsWorkspace.vue'
import DataProvenance from './components/DataProvenance.vue'
import { timestampLabel, timestampValue, type AnalysisTiming } from './provenance'
import type { FindingPage } from './findings-types'
import { useSearch } from './useSearch'
import { useExplorer } from './useExplorer'
import { projectResults } from './search'
import { request } from './api'
import { projectRepositoryUrl } from './project-links'
const explorer = useExplorer()
const { filters, input, target, selection } = explorer
const { rows, projects, busy, total, projectsTotal, error, countError, hasMore, displayed, pending, more, canRetry, retry, retryCount } = useSearch(selection)
const about = ref(false)
function studyFromLocation(): FindingPage | undefined {
  const routes: Record<string, FindingPage> = { '#findings': 'overview', '#findings/overview': 'overview', '#findings/requirements': 'requirements', '#findings/languages': 'languages', '#findings/mappings': 'mappings', '#findings/coupling': 'coupling', '#findings/mentions': 'mentions', '#findings/missing-urls': 'missing-urls' }
  return routes[window.location.hash]
}
function isFindingsLink() { return Boolean(studyFromLocation()) }
const activeView = ref<'responses' | 'findings'>(isFindingsLink() ? 'findings' : 'responses')
const selectedStudy = ref<FindingPage>(studyFromLocation() || 'overview')
const findingsVisited = ref(activeView.value === 'findings')
function syncView() {
  activeView.value = isFindingsLink() ? 'findings' : 'responses'
  if (activeView.value === 'findings') {
    findingsVisited.value = true
    selectedStudy.value = studyFromLocation() || 'overview'
  }
}
function updateLocation() {
  const studyHash = selectedStudy.value === 'overview' ? '#findings' : `#findings/${selectedStudy.value}`
  const hash = activeView.value === 'responses' ? '#responses' : studyHash
  if (window.location.hash !== hash) window.history.pushState(null, '', hash)
}
function chooseView(view: 'responses' | 'findings') {
  activeView.value = view
  if (view === 'findings') findingsVisited.value = true
  updateLocation()
}
function chooseStudy(study: FindingPage) { selectedStudy.value = study; updateLocation() }
onMounted(() => window.addEventListener('hashchange', syncView))
onBeforeUnmount(() => window.removeEventListener('hashchange', syncView))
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
  <main class="explorer" :class="{ 'has-results': displayed }">
    <header class="masthead">
      <h1 data-testid="app-title" class="brand-title">Learn from the BEST</h1>
      <p class="lede">Explore the OpenSSF Best Practices assessments, from individual responses to patterns across projects.</p>
      <p class="independence">An <strong>independent community project</strong>, built by <a href="https://reponomics.org" target="_blank" rel="noopener noreferrer">Reponomics</a>. No affiliation with or endorsement by OpenSSF or the Best Practices contributors.</p>
    </header>
    <div class="workspace-navigation">
      <WorkspaceTabs :model-value="activeView" @update:model-value="chooseView" />
      <button data-testid="about-open" class="about-launcher" type="button" aria-haspopup="dialog" :aria-expanded="about" @click="about = true">About the data</button>
    </div>
    <div v-show="activeView === 'responses'" id="panel-responses" data-testid="panel-responses" role="tabpanel" aria-labelledby="view-responses" class="workspace-panel">
    <section class="workspace-toolbar" aria-label="Search and filters">
      <SearchBar :model-value="input" :target="target" :disabled="filters.includeEmpty" @update:model-value="explorer.changeInput" @choose="explorer.choose" />
      <div class="justification-control">
        <button type="button" role="switch" data-testid="justification-toggle" :aria-checked="!filters.includeEmpty" @click="explorer.updateFilters({ ...filters, includeEmpty: !filters.includeEmpty })"><span class="switch-track" aria-hidden="true"><span /></span>{{ filters.includeEmpty ? 'All responses' : 'Justifications' }}</button>
      </div>
      <FilterPanel :filters="filters" @update:filters="explorer.updateFilters" @clear-filters="explorer.clearFilters" />
    </section>
    <section data-testid="search-results" class="results-region" aria-label="Search results" :aria-busy="busy">
      <div v-if="displayed || busy" class="results-heading" data-testid="results-heading">
        <div data-testid="results-summary" class="results-summary" role="status" aria-live="polite" :aria-busy="busy || Boolean(displayed && total === null && !countError)">
          <h2 v-if="displayed && total !== null">{{ total.toLocaleString() }} {{ unit }}<span v-if="!displayedProjects && projectsTotal !== null" data-testid="results-project-count"><span aria-hidden="true">{{ ' | ' }}</span>{{ projectsTotal.toLocaleString() }} {{ projectsTotal === 1 ? 'project' : 'projects' }}</span><span v-if="displayedProjects && displayed.filters.conditions.length"> matching every condition</span></h2>
          <h2 v-else-if="!displayed">Searching assessments</h2>
          <span v-if="busy || pending && displayed && !error" class="activity" data-testid="results-activity">Updating results…</span>
          <span v-else-if="displayed && total === null && !countError" class="activity" data-testid="results-activity">Counting...</span>
        </div>
      </div>
      <div v-if="busy && !hasResults" data-testid="results-loading" class="rr-shuffle" aria-hidden="true"><span class="rr-deck"><i></i><i></i><i></i><i></i></span><p class="rr-shuffle-label">Shuffling the catalogue…</p></div>
      <div v-if="error" data-testid="results-error" role="alert" class="message">{{ error }}<span v-if="hasResults"> Previous results remain below.</span><Button v-if="canRetry" data-testid="results-retry" label="Retry search" text size="small" @click="retry" /></div>
      <div v-if="countError" data-testid="results-count-error" class="message">The full count could not load. <Button data-testid="results-retry-count" label="Retry count" text size="small" @click="retryCount" /></div>
      <div v-if="displayed && !hasResults && !busy" data-testid="results-empty" class="empty-state"><h3>No matches for these filters.</h3><p>Try a shorter phrase or remove a filter.</p><Button data-testid="results-reset" label="Reset search" outlined @click="explorer.reset" /></div>
      <div v-if="displayedProjects" class="result-list is-dealt">
        <ProjectCard v-for="project in projects" :key="project.id" :project="project" :conditions="displayed?.filters.conditions || []" @project="explorer.browse" @criterion="explorer.filterCriterion" />
      </div>
      <div v-else class="result-list is-dealt">
        <template v-for="(row, index) in rows" :key="`${row.project_id}:${row.criterion}`">
          <h3 v-if="groupHeading(index)" data-testid="response-group-heading" class="group-heading">{{ groupHeading(index) }}</h3>
          <ResponseCard :row="row" :style="{ '--i': Math.min(index, 8) }" :query="displayed?.query || ''" @project="explorer.filterProject" @criterion="explorer.filterCriterion" />
        </template>
      </div>
      <div v-if="hasMore" class="more"><Button data-testid="results-load-more" label="Load more" outlined :loading="busy" :disabled="busy || pending" @click="more" /></div>
    </section>
    </div>
    <div v-show="activeView === 'findings'" id="panel-findings" data-testid="panel-findings" role="tabpanel" aria-labelledby="view-findings" class="workspace-panel">
      <FindingsWorkspace v-if="findingsVisited" :study="selectedStudy" @select="chooseStudy" />
    </div>
    <footer data-testid="data-attribution" class="data-credit" aria-label="Licensing and attribution">
      <p><span v-if="activeView === 'responses'" data-testid="search-retrieval">{{ retrievalLabel }} · </span><a href="/licenses/CDLA-Permissive-2.0/LICENSE.txt" target="_blank" rel="noopener noreferrer">CDLA-Permissive-2.0</a>; older content: <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener noreferrer">CC BY 3.0</a> or later, as applicable</p>
      <p>Source: <a href="https://www.bestpractices.dev/" target="_blank" rel="noopener noreferrer">OpenSSF Best Practices badge contributors</a>.</p>
      <p>Application: <a data-testid="footer-app-license" :href="`${projectRepositoryUrl}/blob/main/LICENSE`" target="_blank" rel="noopener noreferrer">MIT License</a> · Copyright (c) 2026 Reponomics</p>
    </footer>
    <Dialog data-testid="about-dialog" v-model:visible="about" modal dismissable-mask :pt="{ pcCloseButton: { root: { class: 'about-close' } } }" header="About the data" class="about-dialog">
      <p>The data for this project is retrieved from the OpenSSF Best Practices badge public API.</p>
      <p>The entire public dataset is downloaded on a daily basis.</p>
      <p>Our goal is to provide an advanced search interface for this rich source of open source project data.</p>
      <p>In addition, we share any interesting findings that we uncover as we work with the data.</p>
      <p>We invite you to partake of these offerings in whatever way you see fit.</p>
      <p>If you discover any interesting or surprising results, or you have a research question you'd like us to investigate, please let us know by <a href="https://github.com/reponomics/learn-from-the-best" target="_blank" rel="noopener noreferrer">filing an Issue</a>.</p>
      <p>It's important to understand the limitations of this interface. Even though we refresh the upstream data on a daily basis, there will undoubtedly be instances where the data reported by us is not in sync with the latest data submitted to bestpractices.dev. For this reason, we do not recommend using this tool to investigate the security posture, or the overall quality, of individual projects or authors. To this end, we try to design the interface in such a way that avoids bringing disproportionate attention to perceived "good" or "bad" qualities of individual projects.</p>
      <p>Instead, we encourage users to engage in queries that pertain to trends and patterns in the Best Practices data, widely speaking.</p>
      <p>For more information regarding the processes and mehodologies that we use in maintaining this project, please visit our <a href="https://github.com/reponomics/learn-from-the-best" target="_blank" rel="noopener noreferrer">GitHub repo</a> - and feel free to get involved, in any way that suits you, we strongly welcome contributors.</p>
      <p>We are grateful to the OpenSSF Best Practices badge contributors, who openly encourage others to download and reuse their data, and who make this data available under a permissive license. For detailed attribution information, visit our <a href="https://github.com/reponomics/learn-from-the-best/blob/main/README.md" target="_blank" rel="noopener noreferrer">repo</a>.</p>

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
    </Dialog>
  </main>
</template>
