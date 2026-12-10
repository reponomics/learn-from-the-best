import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import { ElOption, ElSelect } from 'element-plus'
import App from './App.vue'
import FilterPanel from './components/FilterPanel.vue'
import { findingStudies, visibleFindingStudies } from './finding-studies'
import { projectMethodologyUrl, projectRepositoryUrl } from './project-links'
import { defaults } from './search'
import { responseGroupHash, type ResponseGroup } from './response-selection'
import { languageResponseHash, type LanguageResponseSelection } from './language-response-selection'
import { readSharedSearch } from './search-sharing'
import { missingUrlResponseSearch, requirementResponseSearch } from './finding-response-search'

let mountedApp: ReturnType<typeof mount> | undefined
let findingsMounts = 0
let languageMounts = 0
let mappingMounts = 0
const FindingsStub = defineComponent({
  props: ['study'],
  emits: ['responses'],
  setup() {
    findingsMounts++
    return { selected: ref('silver') }
  },
  template: `<label>Finding selection<input :data-testid="study === 'baseline-requirements' ? 'baseline-requirement-selection' : 'requirement-selection'" v-model="selected" aria-label="Finding selection"></label>`,
})
const LanguagesStub = defineComponent({
  emits: ['language-responses'],
  setup() { languageMounts++; return { query: ref('') } },
  template: '<label>Language study filter<input data-testid="language-study-filter" v-model="query" aria-label="Language study filter"></label>',
})
const MappingsStub = defineComponent({
  setup() { mappingMounts++; return { query: ref('') } },
  template: '<label>Mapping study filter<input data-testid="mapping-study-filter" v-model="query" aria-label="Mapping study filter"></label>',
})
function explorationStub(name: string) {
  return defineComponent({
    setup() {
      return { query: ref('') }
    },
    template: `<label>${name} filter<input data-testid="${name}-study-filter" v-model="query" aria-label="${name} filter"></label>`,
  })
}
const MissingUrlsStub = explorationStub('missing-urls')
function createApp() {
  mountedApp = mount(App, {
    attachTo: document.body,
    global: { stubs: { FindingsView: FindingsStub, LanguageFindings: LanguagesStub, MappingFindings: MappingsStub, CouplingFindings: explorationStub('coupling'), MentionFindings: explorationStub('mentions'), MissingUrlFindings: MissingUrlsStub, ElDialog: true } },
  })
  return mountedApp
}
async function settleSharing() {
  await vi.advanceTimersByTimeAsync(160)
  await flushPromises()
}
beforeEach(() => {
  findingsMounts = 0
  languageMounts = 0
  mappingMounts = 0
  window.history.replaceState(null, '', '/')
  vi.useFakeTimers()
  vi.stubGlobal('fetch', vi.fn(async (path: string) => ({ ok: true, json: async () => {
    if (path === '/api/dataset') return { checked_at: '2026-12-01T12:00:00Z' }
    if (path.includes('/api/count')) return { total: 0, projects_total: 0 }
    return { rows: [], has_more: false, next_after: 0, query_ms: 0 }
  } })))
})
afterEach(() => {
  // Failed assertions must not leave hashchange listeners active in later tests.
  if (mountedApp?.exists()) mountedApp.unmount()
  mountedApp = undefined
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
  window.history.replaceState(null, '', '/')
})

describe('workspace tabs', () => {
  it('opens the missing-URL search and restores its selected study when returning', async () => {
    window.history.replaceState(null, '', '/#findings/missing-urls')
    const app = createApp()
    await app.get('[data-testid="missing-urls-study-filter"]').setValue('silver')
    app.getComponent(MissingUrlsStub).vm.$emit('responses', missingUrlResponseSearch('silver', 'external_dependencies'))
    await flushPromises()
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(readSharedSearch(window.location.hash)?.filters).toMatchObject({
      statuses: ['Met'], baselineLevel: 'none', metalLevel: ['silver'], metal: [100, 199],
      advanced: { met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
    })
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/missing-urls')
    expect(app.get('[data-testid="missing-urls-study-filter"]').element).toHaveProperty('value', 'silver')
  })

  it('opens the Baseline companion independently, retains both studies, and shares editable Baseline responses', async () => {
    window.history.replaceState(null, '', '/#findings/baseline-requirements')
    const app = createApp()
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('baseline-requirements')
    expect(app.get('.study-navigation a[aria-current="page"]').attributes('href')).toBe('#findings/baseline-requirements')
    await app.get('[data-testid="baseline-requirement-selection"]').setValue('baseline-2')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('baseline-requirements')
    expect(app.get('[data-testid="baseline-requirement-selection"]').element).toHaveProperty('value', 'baseline-2')
    expect(app.get('[data-testid="requirement-selection"]').isVisible()).toBe(false)
    expect(findingsMounts).toBe(2)
    const baselineStudy = app.findAllComponents(FindingsStub).find(component => component.props('study') === 'baseline-requirements')!
    const selection = requirementResponseSearch({ level: 'baseline-3', mode: 'remaining', value: 1, criteria_count: 21 }, 'osps_qa_07_01')
    baselineStudy.vm.$emit('responses', selection)
    await flushPromises()
    expect(readSharedSearch(window.location.hash)).toEqual(selection)
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    const panel = app.getComponent(FilterPanel)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Unmet'] })
    await settleSharing()
    expect(readSharedSearch(window.location.hash)?.filters).toMatchObject({ baseline: [295, 295], baselineLevel: ['baseline-3'], metalLevel: 'none', statuses: ['Unmet'] })
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/baseline-requirements')
    expect(app.get('[data-testid="baseline-requirement-selection"]').element).toHaveProperty('value', 'baseline-2')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
  })

  it('opens language-filtered responses and retains refinements when returning through the study', async () => {
    window.history.replaceState(null, '', '/#findings/languages')
    const app = createApp()
    const language: LanguageResponseSelection = { language: { id: 'shell', label: 'Shell' }, level: 'gold' }
    app.getComponent(LanguagesStub).vm.$emit('language-responses', language)
    await flushPromises()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { languages: [{ id: 'shell' }], metal: [300, 300], responseGroup: null, statuses: [] } })
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(document.activeElement).toBe(app.get('#workspace').element)
    const panel = app.getComponent(FilterPanel)
    expect(panel.props('filters')).toMatchObject({ languages: [language.language], metal: [300, 300], responseGroup: null })
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Met'] })
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(app.get('[data-testid="language-study-filter"]').isVisible()).toBe(true)
    await app.get('[data-testid="view-responses"]').trigger('click')
    expect(panel.props('filters').statuses).toEqual(['Met'])
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { languages: [{ id: 'shell' }], metal: [300, 300], responseGroup: null, statuses: ['Met'] } })
  })

  it('restores language links on reload and history navigation without reapplying unchanged selections', async () => {
    const language: LanguageResponseSelection = { language: { id: 'c++', label: 'C++' }, level: 'silver' }
    window.history.replaceState(null, '', `/${languageResponseHash(language)}`)
    const app = createApp()
    const panel = app.getComponent(FilterPanel)
    expect(panel.props('filters')).toMatchObject({ languages: [language.language], metal: [200, 299] })
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Unmet'] })
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters').statuses).toEqual(['Unmet'])
    const replacement = { language: { id: 'python', label: 'Python' }, level: 'passing' as const }
    window.history.replaceState(null, '', languageResponseHash(replacement))
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters')).toMatchObject({ languages: [replacement.language], metal: [100, 199], statuses: [] })
    window.history.replaceState(null, '', '#responses')
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters')).toMatchObject({ languages: [], metal: null })
  })

  it('serializes language refinements and removes only the cleared language constraint', async () => {
    const language: LanguageResponseSelection = { language: { id: 'shell', label: 'Shell' }, level: 'gold' }
    window.history.replaceState(null, '', `/${languageResponseHash(language)}`)
    const app = createApp()
    const panel = app.getComponent(FilterPanel)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), metal: [200, 299], statuses: ['Met'] })
    await settleSharing()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { languages: [{ id: 'shell' }], metal: [200, 299], statuses: ['Met'] } })
    panel.vm.$emit('update:filters', { ...panel.props('filters'), languages: [] })
    await settleSharing()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { languages: [], metal: [200, 299], statuses: ['Met'] } })
    expect(panel.props('filters')).toMatchObject({ metal: [200, 299], statuses: ['Met'] })
    await app.get('[data-testid="view-findings"]').trigger('click')
    await app.get('[data-testid="view-responses"]').trigger('click')
    expect(panel.props('filters').languages).toEqual([])
  })

  it('replaces a language selection with an exact requirements group and back again', async () => {
    const language: LanguageResponseSelection = { language: { id: 'shell', label: 'Shell' }, level: 'gold' }
    window.history.replaceState(null, '', `/${languageResponseHash(language)}`)
    const app = createApp()
    const panel = app.getComponent(FilterPanel)
    const group: ResponseGroup = { study: 'requirements', level: 'silver', remaining: 1, criterion: 'access_continuity', generation: 'a'.repeat(64) }
    window.history.replaceState(null, '', responseGroupHash(group))
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters')).toMatchObject({ responseGroup: group, languages: [], metal: null })
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters').responseGroup).toEqual(group)
    window.history.replaceState(null, '', languageResponseHash(language))
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters')).toMatchObject({ responseGroup: null, languages: [language.language], metal: [300, 300] })
  })

  it('preserves ordinary language and badge refinements when leaving a requirements group', async () => {
    const group: ResponseGroup = { study: 'requirements', level: 'silver', remaining: 1, criterion: 'access_continuity', generation: 'a'.repeat(64) }
    window.history.replaceState(null, '', `/${responseGroupHash(group)}`)
    const app = createApp()
    const panel = app.getComponent(FilterPanel)
    const languages = [{ id: 'shell', label: 'Shell' }]
    panel.vm.$emit('update:filters', { ...panel.props('filters'), languages, metal: [200, 299] })
    await flushPromises()
    window.history.replaceState(null, '', '#responses')
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters')).toMatchObject({ responseGroup: null, languages, metal: [200, 299] })
  })

  it('opens a progress-filtered search from a study and retains study and response selections across tabs', async () => {
    window.history.replaceState(null, '', '/#findings/requirements')
    const app = createApp()
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    const group = { criterion: 'access_continuity' }
    const selection = { query: '', filters: { ...defaults(), criteria: [{ id: group.criterion }], metalLevel: ['silver'] as ['silver'], baselineLevel: 'none' as const, metal: [198, 198] as [number, number] } }
    app.getComponent(FindingsStub).vm.$emit('responses', selection)
    await flushPromises()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { responseGroup: null, metal: [198, 198], criteria: [{ id: group.criterion }], metalLevel: ['silver'], baselineLevel: 'none', statuses: [] } })
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(document.activeElement).toBe(app.get('#workspace').element)
    const panel = app.getComponent(FilterPanel)
    expect(panel.props('filters')).toMatchObject({ responseGroup: null, metal: [198, 198], criteria: [{ id: group.criterion }],
      metalLevel: ['silver'], baselineLevel: 'none', includeEmpty: true, statuses: [] })
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Unmet'] })
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    await app.get('[data-testid="view-responses"]').trigger('click')
    expect(panel.props('filters').statuses).toEqual(['Unmet'])
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { responseGroup: null, metal: [198, 198], criteria: [{ id: group.criterion }], metalLevel: ['silver'], baselineLevel: 'none', statuses: ['Unmet'] } })
  })

  it('restores a response-group link on reload and does not resurrect it after removing the group', async () => {
    const group: ResponseGroup = { study: 'requirements', level: 'gold', remaining: 3, criterion: 'hardened_site', generation: 'b'.repeat(64) }
    window.history.replaceState(null, '', `/${responseGroupHash(group)}`)
    const app = createApp()
    const panel = app.getComponent(FilterPanel)
    expect(panel.props('filters')).toMatchObject({ responseGroup: group, criteria: [{ id: 'hardened_site' }], metalLevel: ['gold'] })
    const replacement = { ...group, level: 'passing' as const, criterion: 'maintained' }
    window.history.replaceState(null, '', responseGroupHash(replacement))
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters').responseGroup).toEqual(replacement)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), responseGroup: null })
    await settleSharing()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: '', filters: { responseGroup: null, criteria: [{ id: 'maintained' }], metalLevel: ['passing'], baselineLevel: 'none' } })
    expect(panel.props('filters').criteria).toEqual([{ id: 'maintained' }])
    window.dispatchEvent(new HashChangeEvent('hashchange')); await flushPromises()
    expect(panel.props('filters').responseGroup).toBeNull()
  })

  it('skips to the workspace without leaving the selected study', async () => {
    window.history.replaceState(null, '', '/#findings/languages')
    const app = createApp()
    await app.get('.skip-link').trigger('click')
    expect(window.location.hash).toBe('#findings/languages')
    expect(document.activeElement).toBe(app.get('#workspace').element)
    expect(app.get('[data-testid="language-study-filter"]').isVisible()).toBe(true)
    expect(app.get('.study-navigation a[aria-current="page"]').attributes('href')).toBe('#findings/languages')
  })

  it('lazy-loads Findings and retains each view while switching', async () => {
    const app = createApp()
    expect(findingsMounts).toBe(0)
    await app.get('[data-testid="response-search"]').setValue('security')
    await app.get('[data-testid="filter-language-tab"]').trigger('click')
    await app.get('[data-testid="lookup-languages"]').setValue('Rust')
    await app.get('[data-testid="view-findings"]').trigger('click')
    await flushPromises()
    expect(window.location.hash).toBe('#findings')
    expect(app.get('[data-testid="panel-findings"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(false)
    expect(app.find('[data-testid="search-retrieval"]').exists()).toBe(false)
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    expect(findingsMounts).toBe(0)
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await app.get('[data-testid="view-responses"]').trigger('click')
    expect(app.get('[data-testid="response-search"]').element).toHaveProperty('value', 'security')
    expect(app.get('[data-testid="lookup-languages"]').element).toHaveProperty('value', 'Rust')
    expect(app.get('[data-testid="filter-language-tab"]').element.closest('[role=tab]')?.getAttribute('aria-selected')).toBe('true')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    expect(findingsMounts).toBe(1)
  })

  it('supports keyboard tab navigation without intercepting filter tabs', async () => {
    const app = createApp()
    const viewTab = (view: string) => app.get(`[data-testid="view-${view}"]`).element.closest('[role="tab"]')!
    const activeTab = () => new DOMWrapper([viewTab('responses'), viewTab('findings')].find(tab => tab.getAttribute('aria-selected') === 'true')!)
    await activeTab().trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(viewTab('findings'))
    expect(viewTab('findings').getAttribute('tabindex')).toBe('0')
    expect(viewTab('responses').getAttribute('tabindex')).toBe('-1')
    await activeTab().trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(viewTab('responses'))
    await activeTab().trigger('keydown', { key: 'ArrowLeft' })
    expect(document.activeElement).toBe(viewTab('findings'))
    await activeTab().trigger('keydown', { key: 'Home' })
    expect(document.activeElement).toBe(viewTab('responses'))
    await app.get('[data-testid="filter-tabs"] [role="tab"][aria-selected="true"]').trigger('keydown', { key: 'End' })
    expect(viewTab('responses').getAttribute('aria-selected')).toBe('true')
    await activeTab().trigger('keydown', { key: 'End' })
    expect(document.activeElement).toBe(viewTab('findings'))
    await activeTab().trigger('keydown', { key: 'Tab' })
    expect(viewTab('findings').getAttribute('aria-selected')).toBe('true')
  })

  it('restores the tab from the URL and follows back/forward fragment changes', async () => {
    window.history.replaceState(null, '', '/#findings')
    const app = createApp()
    expect(app.get('[data-testid="panel-findings"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    expect(findingsMounts).toBe(0)
    window.history.replaceState(null, '', '/#responses')
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    window.history.replaceState(null, '', '/#findings')
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.get('[data-testid="panel-findings"]').isVisible()).toBe(true)
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('overview')
    window.history.replaceState(null, '', '/#unknown')
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    const remove = vi.spyOn(window, 'removeEventListener')
    app.unmount()
    expect(remove).toHaveBeenCalledWith('hashchange', expect.any(Function))
    remove.mockRestore()
  })

  it('switches studies in place, retaining filters and the selected study across workspace tabs', async () => {
    const app = createApp()
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(languageMounts).toBe(0)
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('languages')
    expect(window.location.hash).toBe('#findings/languages')
    expect(app.get('[data-testid="requirement-selection"]').isVisible()).toBe(false)
    await app.get('[data-testid="language-study-filter"]').setValue('Rust')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('overview')
    expect(window.location.hash).toBe('#findings')
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="language-study-filter"]').isVisible()).toBe(false)
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    expect(window.location.hash).toBe('#findings/requirements')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('languages')
    expect(app.get('[data-testid="language-study-filter"]').element).toHaveProperty('value', 'Rust')
    await app.get('[data-testid="view-responses"]').trigger('click')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/languages')
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('languages')
    expect(findingsMounts).toBe(1)
    expect(languageMounts).toBe(1)
  })

  it.each(['#findings', '#findings/overview'])('opens the index at %s without mounting studies', async hash => {
    window.history.replaceState(null, '', `/${hash}`)
    const app = createApp()
    const index = app.get('[data-testid="findings-index"]')
    expect(index.isVisible()).toBe(true)
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('overview')
    const overviewOption = app.findAllComponents(ElOption).find(option => option.props('value') === 'overview')!
    expect(index.get('[data-testid="findings-index-title"]').text()).toBe(overviewOption.props('label'))
    const methodology = index.get('[data-testid="findings-methodology"]')
    expect(methodology.isVisible()).toBe(true)
    expect(methodology.get('[data-testid="project-repository-link"]').attributes('href')).toBe(projectRepositoryUrl)
    expect(methodology.get('[data-testid="project-methodology-link"]').attributes('href')).toBe(projectMethodologyUrl)
    const entries = index.findAll('[data-testid="finding-index-entry"]')
    expect(entries).toHaveLength(4)
    expect(visibleFindingStudies.map(study => study.id)).toEqual(['requirements', 'baseline-requirements', 'missing-urls', 'languages'])
    const choices = app.getComponent('[data-testid="finding-study"]').findAllComponents(ElOption).map(option => option.props('value'))
    expect(choices).toEqual(['overview', ...visibleFindingStudies.map(study => study.id)])
    for (const hidden of ['mappings', 'coupling', 'mentions']) {
      expect(app.find(`a[href="#findings/${hidden}"]`).exists()).toBe(false)
    }
    for (const [position, study] of visibleFindingStudies.entries()) {
      const entry = entries[position]!
      const link = entry.get('[data-testid="finding-index-link"]')
      expect(link.attributes('href')).toBe(`#findings/${study.id}`)
      expect(link.text()).toContain(study.title)
      expect(entry.get('[data-testid="finding-index-description"]').text()).toBe(study.description)
    }
    expect(findingsMounts + languageMounts + mappingMounts).toBe(0)
    expect(app.find('[data-testid="coupling-study-filter"]').exists()).toBe(false)
    expect(app.find('[data-testid="mentions-study-filter"]').exists()).toBe(false)
    expect(app.find('[data-testid="missing-urls-study-filter"]').exists()).toBe(false)
  })

  it('opens an index link through fragment navigation and returns to the index through history', async () => {
    window.history.replaceState(null, '', '/#findings')
    const app = createApp()
    const href = app.get('[data-testid="finding-index-link"][data-study="requirements"]').attributes('href')!
    window.history.replaceState(null, '', href)
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('requirements')
    expect(app.get('[data-testid="requirement-selection"]').isVisible()).toBe(true)
    expect(app.find('[data-testid="findings-index"]').exists()).toBe(false)
    expect(document.activeElement).toBe(app.get('#selected-study').element)
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    window.history.replaceState(null, '', '#findings')
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    expect(findingsMounts).toBe(1)
  })

  it('opens a linked study directly and restores study choices on history navigation', async () => {
    window.history.replaceState(null, '', '/#findings/languages')
    const app = createApp()
    expect(findingsMounts).toBe(0)
    expect(languageMounts).toBe(1)
    expect(app.get('[data-testid="panel-findings"]').isVisible()).toBe(true)
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('languages')
    const push = vi.spyOn(window.history, 'pushState')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(push).not.toHaveBeenCalled()
    for (const study of findingStudies) {
      const hash = `#findings/${study.id}`
      window.history.replaceState(null, '', hash)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
      await flushPromises()
      expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe(study.id)
    }
    expect(findingsMounts).toBe(2)
    expect(languageMounts).toBe(1)
    expect(mappingMounts).toBe(1)
  })

  it('links to mappings and preserves visited study selections', async () => {
    window.history.replaceState(null, '', '/#findings/mappings')
    const app = createApp()
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe('mappings')
    expect(findingsMounts).toBe(0)
    await app.get('[data-testid="mapping-study-filter"]').setValue('test')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await flushPromises()
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('mappings')
    expect(app.get('[data-testid="mapping-study-filter"]').element).toHaveProperty('value', 'test')
    await app.get('[data-testid="view-responses"]').trigger('click')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/mappings')
    expect(mappingMounts).toBe(1)
  })

  it.each(['coupling', 'mentions', 'missing-urls'])('links directly to %s and preserves its filters on study changes', async study => {
    window.history.replaceState(null, '', `/#findings/${study}`)
    const app = createApp()
    expect(app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).props('modelValue')).toBe(study)
    expect(findingsMounts).toBe(0)
    await app.get(`[data-testid="${study}-study-filter"]`).setValue('tests')
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue('requirements')
    await flushPromises()
    await app.getComponent('[data-testid="finding-study"]').getComponent(ElSelect).setValue(study)
    expect(app.get(`[data-testid="${study}-study-filter"]`).element).toHaveProperty('value', 'tests')
    expect(window.location.hash).toBe(`#findings/${study}`)
  })
})
