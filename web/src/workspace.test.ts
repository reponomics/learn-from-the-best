import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import PrimeVue from 'primevue/config'
import App from './App.vue'
import { findingStudies } from './finding-studies'
import { projectMethodologyUrl, projectRepositoryUrl } from './project-links'

let mountedApp: ReturnType<typeof mount> | undefined
let findingsMounts = 0
let languageMounts = 0
let mappingMounts = 0
const FindingsStub = defineComponent({
  setup() {
    findingsMounts++
    return { selected: ref('silver') }
  },
  template: '<label>Finding selection<input data-testid="requirement-selection" v-model="selected" aria-label="Finding selection"></label>',
})
const LanguagesStub = defineComponent({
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
function createApp() {
  mountedApp = mount(App, {
    attachTo: document.body,
    global: { plugins: [[PrimeVue, { unstyled: true }]], stubs: { FindingsView: FindingsStub, LanguageFindings: LanguagesStub, MappingFindings: MappingsStub, CouplingFindings: explorationStub('coupling'), MentionFindings: explorationStub('mentions'), MissingUrlFindings: explorationStub('missing-urls'), Dialog: true } },
  })
  return mountedApp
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
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await app.get('[data-testid="view-responses"]').trigger('click')
    expect(app.get('[data-testid="response-search"]').element).toHaveProperty('value', 'security')
    expect(app.get('[data-testid="lookup-languages"]').element).toHaveProperty('value', 'Rust')
    expect(app.get('[data-testid="filter-language-tab"]').attributes('aria-selected')).toBe('true')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    expect(findingsMounts).toBe(1)
  })

  it('supports keyboard tab navigation without intercepting filter tabs', async () => {
    const app = createApp()
    const tabs = app.get('[data-testid="workspace-tabs"]')
    await tabs.trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(app.get('[data-testid="view-findings"]').element)
    expect(app.get('[data-testid="view-findings"]').attributes('tabindex')).toBe('0')
    expect(app.get('[data-testid="view-responses"]').attributes('tabindex')).toBe('-1')
    await tabs.trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(app.get('[data-testid="view-responses"]').element)
    await tabs.trigger('keydown', { key: 'ArrowLeft' })
    expect(document.activeElement).toBe(app.get('[data-testid="view-findings"]').element)
    await tabs.trigger('keydown', { key: 'Home' })
    expect(document.activeElement).toBe(app.get('[data-testid="view-responses"]').element)
    await app.get('[data-testid="filter-tabs"]').trigger('keydown', { key: 'End' })
    expect(app.get('[data-testid="view-responses"]').attributes('aria-selected')).toBe('true')
    await tabs.trigger('keydown', { key: 'End' })
    expect(document.activeElement).toBe(app.get('[data-testid="view-findings"]').element)
    await tabs.trigger('keydown', { key: 'Tab' })
    expect(app.get('[data-testid="view-findings"]').attributes('aria-selected')).toBe('true')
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
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'overview')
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
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await app.get('[data-testid="finding-study"]').setValue('languages')
    expect(window.location.hash).toBe('#findings/languages')
    expect(app.get('[data-testid="requirement-selection"]').isVisible()).toBe(false)
    await app.get('[data-testid="language-study-filter"]').setValue('Rust')
    await app.get('[data-testid="finding-study"]').setValue('overview')
    expect(window.location.hash).toBe('#findings')
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="language-study-filter"]').isVisible()).toBe(false)
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    expect(window.location.hash).toBe('#findings/requirements')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    await app.get('[data-testid="finding-study"]').setValue('languages')
    expect(app.get('[data-testid="language-study-filter"]').element).toHaveProperty('value', 'Rust')
    await app.get('[data-testid="view-responses"]').trigger('click')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/languages')
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'languages')
    expect(findingsMounts).toBe(1)
    expect(languageMounts).toBe(1)
  })

  it.each(['#findings', '#findings/overview'])('opens the index at %s without mounting studies', async hash => {
    window.history.replaceState(null, '', `/${hash}`)
    const app = createApp()
    const index = app.get('[data-testid="findings-index"]')
    expect(index.isVisible()).toBe(true)
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'overview')
    const overviewOption = app.get('[data-testid="finding-study"] option[value="overview"]')
    expect(index.get('[data-testid="findings-index-title"]').text()).toBe(overviewOption.text())
    const methodology = index.get('[data-testid="findings-methodology"]')
    expect(methodology.isVisible()).toBe(true)
    expect(methodology.get('[data-testid="project-repository-link"]').attributes('href')).toBe(projectRepositoryUrl)
    expect(methodology.get('[data-testid="project-methodology-link"]').attributes('href')).toBe(projectMethodologyUrl)
    const entries = index.findAll('[data-testid="finding-index-entry"]')
    expect(entries).toHaveLength(findingStudies.length)
    for (const [position, study] of findingStudies.entries()) {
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
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'requirements')
    expect(app.get('[data-testid="requirement-selection"]').isVisible()).toBe(true)
    expect(app.find('[data-testid="findings-index"]').exists()).toBe(false)
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    window.history.replaceState(null, '', '#findings')
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await flushPromises()
    expect(app.get('[data-testid="findings-index"]').isVisible()).toBe(true)
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    expect(findingsMounts).toBe(1)
  })

  it('opens a linked study directly and restores study choices on history navigation', async () => {
    window.history.replaceState(null, '', '/#findings/languages')
    const app = createApp()
    expect(findingsMounts).toBe(0)
    expect(languageMounts).toBe(1)
    expect(app.get('[data-testid="panel-findings"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'languages')
    const push = vi.spyOn(window.history, 'pushState')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(push).not.toHaveBeenCalled()
    for (const study of findingStudies) {
      const hash = `#findings/${study.id}`
      window.history.replaceState(null, '', hash)
      window.dispatchEvent(new HashChangeEvent('hashchange'))
      await flushPromises()
      expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', study.id)
    }
    expect(findingsMounts).toBe(1)
    expect(languageMounts).toBe(1)
    expect(mappingMounts).toBe(1)
  })

  it('links to mappings and preserves visited study selections', async () => {
    window.history.replaceState(null, '', '/#findings/mappings')
    const app = createApp()
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', 'mappings')
    expect(findingsMounts).toBe(0)
    await app.get('[data-testid="mapping-study-filter"]').setValue('test')
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    await app.get('[data-testid="requirement-selection"]').setValue('gold')
    await flushPromises()
    expect(app.get('[data-testid="requirement-selection"]').element).toHaveProperty('value', 'gold')
    await app.get('[data-testid="finding-study"]').setValue('mappings')
    expect(app.get('[data-testid="mapping-study-filter"]').element).toHaveProperty('value', 'test')
    await app.get('[data-testid="view-responses"]').trigger('click')
    await app.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe('#findings/mappings')
    expect(mappingMounts).toBe(1)
  })

  it.each(['coupling', 'mentions', 'missing-urls'])('links directly to %s and preserves its filters on study changes', async study => {
    window.history.replaceState(null, '', `/#findings/${study}`)
    const app = createApp()
    expect(app.get('[data-testid="finding-study"]').element).toHaveProperty('value', study)
    expect(findingsMounts).toBe(0)
    await app.get(`[data-testid="${study}-study-filter"]`).setValue('tests')
    await app.get('[data-testid="finding-study"]').setValue('requirements')
    await flushPromises()
    await app.get('[data-testid="finding-study"]').setValue(study)
    expect(app.get(`[data-testid="${study}-study-filter"]`).element).toHaveProperty('value', 'tests')
    expect(window.location.hash).toBe(`#findings/${study}`)
  })
})
