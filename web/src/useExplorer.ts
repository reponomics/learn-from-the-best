import { normalizeAdvanced } from './advanced-filters'
import { computed, ref } from 'vue'
import { defaults, removeFilter, projectResults } from './search'
import type { Criterion, Filters, Project, SearchTarget, Selection, Suggestion } from './types'
import type { ResponseGroup } from './response-selection'
import type { LanguageResponseSelection } from './language-response-selection'
import { languageResponseSearch } from './finding-response-search'

export function useExplorer() {
  const filters = ref<Filters>(defaults()), query = ref(''), input = ref('')
  const target = ref<SearchTarget>('responses')
  const selection = computed(() => ({ query: query.value, filters: filters.value }))
  const isProjects = computed(() => projectResults(filters.value))
  function changeInput(value: string) {
    if (value && target.value === 'responses' && filters.value.advanced?.justification_present === 'no') {
      filters.value = { ...filters.value, advanced: normalizeAdvanced({ ...filters.value.advanced, justification_present: 'any' }) }
    }
    input.value = value; if (target.value === 'responses') query.value = value
  }
  function find(kind: SearchTarget) {
    if (kind === 'responses' && isProjects.value) {
      filters.value = { ...filters.value, conditions: [], projectsOnly: false }
    }
    target.value = kind; input.value = kind === 'responses' ? query.value : ''
  }
  function returnToSearch() { target.value = isProjects.value ? 'projects' : 'responses'; input.value = isProjects.value ? '' : query.value }
  function restore(value: Selection) {
    // Search filters are JSON data; copying also detaches nested Vue proxies.
    filters.value = JSON.parse(JSON.stringify(value.filters)) as Filters
    query.value = value.query
    returnToSearch()
  }
  function choose(option: Suggestion) {
    if (option.project) filterProject(option.project)
    if (option.language && !filters.value.languages.some(item => item.id === option.language!.id)) filters.value.languages.push(option.language)
    if (option.criterion) filterCriterion(option.criterion)
    returnToSearch()
  }
  function clearFilters() {
    filters.value = defaults(); input.value = query.value; target.value = 'responses'
  }
  function reset() { query.value = ''; clearFilters() }
  function browse(project: Project) { reset(); filters.value.projects = [project] }
  function openResponseGroup(group: ResponseGroup) {
    reset()
    filters.value = { ...defaults(), responseGroup: { ...group }, criteria: [{ id: group.criterion }],
      metalLevel: [group.level], baselineLevel: 'none', includeEmpty: true }
  }
  function openLanguageResponses(value: LanguageResponseSelection) {
    restore(languageResponseSearch(value))
  }
  function filterProject(project: Project) {
    if (!filters.value.projects.some(item => item.id === project.id)) filters.value.projects.push(project)
  }
  function filterCriterion(criterion: Criterion) {
    if (isProjects.value) find('responses')
    if (!filters.value.criteria.some(item => item.id === criterion.id)) filters.value.criteria.push(criterion)
    filters.value.metalLevel = 'all'; filters.value.baselineLevel = 'all'
  }
  function remove(key: keyof Filters) { filters.value = removeFilter(filters.value, key) }
  function updateFilters(value: Filters) {
    const wasProjects = isProjects.value
    filters.value = { ...value, includeEmpty: true, advanced: normalizeAdvanced(value.advanced) }
    if (value.advanced?.justification_present === 'no') {
      query.value = ''; input.value = ''; target.value = 'responses'
      filters.value = { ...filters.value, conditions: [], projectsOnly: false }
    } else if (wasProjects !== isProjects.value) returnToSearch()
  }
  return { filters, query, input, target, selection, isProjects, changeInput, find, choose, clearFilters, reset, browse,
    filterProject, filterCriterion, remove, updateFilters, openResponseGroup, openLanguageResponses, restore }
}
