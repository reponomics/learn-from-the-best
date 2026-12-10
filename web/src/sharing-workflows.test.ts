import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent } from 'vue'
import App from './App.vue'
import FilterPanel from './components/FilterPanel.vue'
import ShareSearch from './components/ShareSearch.vue'
import { defaults, searchParams } from './search'
import { readSharedSearch, sharedSearchHash } from './search-sharing'
import { languageResponseHash } from './language-response-selection'
import { responseGroupHash, type ResponseGroup } from './response-selection'
import type { Answer, Selection } from './types'

const FindingsStub = defineComponent({
  props: ['study'], emits: ['responses', 'language-responses', 'select'],
  template: '<div id="selected-study" tabindex="-1">Study {{ study }}</div>',
})
const answer: Answer = { project_id: 234, project_name: 'Example project', criterion: 'build_reproducible', text: 'We support reproducible builds.', status: 'Met', track: 'metal', level: 'gold' }
let wrappers: VueWrapper[]
let fetch: ReturnType<typeof vi.fn>, writeText: ReturnType<typeof vi.fn>
function response(data: object) { return { ok: true, json: async () => data } }
function fixture(withScore = true): Selection {
  return { query: 'reproducible builds', filters: { ...defaults(), criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'], metal: withScore ? [200, 300] : null } }
}
function start(path = '/') {
  window.history.replaceState(null, '', path)
  const wrapper = mount(App, { attachTo: document.body, global: { stubs: { FindingsWorkspace: FindingsStub, ElDialog: true } } })
  wrappers.push(wrapper)
  return wrapper
}
async function settle() { await vi.advanceTimersByTimeAsync(180); await flushPromises() }
function searchCalls(route = '/api/search') {
  return fetch.mock.calls.map(([address]) => new URL(address, window.location.origin)).filter(url => url.pathname === route)
}
async function navigate(hash: string) {
  window.history.replaceState(null, '', hash)
  window.dispatchEvent(new PopStateEvent('popstate'))
  window.dispatchEvent(new HashChangeEvent('hashchange'))
  await flushPromises()
}

beforeEach(() => {
  wrappers = []
  window.history.replaceState(null, '', '/')
  vi.useFakeTimers()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  fetch = vi.fn(async (address: string) => {
    const path = new URL(address, window.location.origin).pathname
    if (path === '/api/dataset') return response({ acquisition_completed_at: '2026-12-03T00:00:00Z' })
    if (path.endsWith('count')) return response({ total: 4, projects_total: 3 })
    if (path === '/api/categories') return response({ categories: [] })
    if (path === '/api/languages') return response({ languages: [] })
    if (path === '/api/criterion') return response({ variants: [] })
    return response({ rows: [answer], has_more: false, next_after: 1, query_ms: 1 })
  })
  writeText = vi.fn(async () => undefined)
  vi.stubGlobal('fetch', fetch)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
})
afterEach(() => {
  wrappers.forEach(wrapper => { if (wrapper.exists()) wrapper.unmount() })
  vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'clipboard')
  document.body.innerHTML = ''
  window.history.replaceState(null, '', '/')
})

describe('shared search workflows', () => {
  it.each([false, true])('restores the shared selection before its first request (score filter=%s)', async withScore => {
    const selection = fixture(withScore)
    const app = start(`/${sharedSearchHash(selection)}`)
    expect(app.get('[data-testid="response-search"]').element).toHaveProperty('value', 'reproducible builds')
    expect(app.getComponent(FilterPanel).props('filters')).toMatchObject(selection.filters)
    expect(app.find('[data-testid="share-search"]').exists()).toBe(true)
    expect(app.findComponent(FindingsStub).exists()).toBe(false)
    expect(searchCalls()).toHaveLength(0)
    await settle()
    expect(searchCalls()).toHaveLength(1)
    expect(searchCalls('/api/count')).toHaveLength(1)
    for (const url of [...searchCalls(), ...searchCalls('/api/count')]) {
      expect(url.searchParams.toString()).toBe(searchParams(selection).toString())
    }
    expect(app.get('[data-testid="results-summary"]').text()).toContain('4 responses')
    expect(app.get('[data-testid="copy-search-link"]').attributes('disabled')).toBeUndefined()
  })

  it('shares ordinary visits by default', async () => {
    const app = start('/')
    expect(app.find('[data-testid="share-search"]').exists()).toBe(true)
    await app.get('[data-testid="response-search"]').setValue('ordinary search')
    await settle()
    expect(app.find('[data-testid="share-search"]').exists()).toBe(true)
    expect(readSharedSearch(window.location.hash)?.query).toBe('ordinary search')
    expect(new URL(app.getComponent(ShareSearch).props('link')).search).toBe('')
    expect(searchCalls()[0]!.searchParams.get('q')).toBe('ordinary search')
  })

  it('replaces the URL after edits and removes cleared filters without adding history entries', async () => {
    const app = start(`/?source=archive${sharedSearchHash(fixture())}`)
    await settle()
    const push = vi.spyOn(window.history, 'pushState')
    const before = window.location.hash
    await app.get('[data-testid="response-search"]').setValue('repeatable builds')
    const panel = app.getComponent(FilterPanel)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Met', 'Unmet'] })
    await flushPromises()
    expect(window.location.hash).toBe(before)
    await settle()
    expect(readSharedSearch(window.location.hash)).toMatchObject({ query: 'repeatable builds', filters: { statuses: ['Met', 'Unmet'], metal: [200, 300] } })
    expect(window.location.search).toBe('?source=archive')
    expect(push).not.toHaveBeenCalled()
    await app.get('[data-testid="filters-clear-all"]').trigger('click')
    await settle()
    expect(readSharedSearch(window.location.hash)).toEqual({ query: 'repeatable builds', filters: defaults() })
  })

  it('holds the previous valid URL while a draft is invalid and disables copying', async () => {
    const app = start(`/${sharedSearchHash(fixture())}`)
    await settle()
    const before = window.location.hash
    await app.get('[data-testid="response-search"]').setValue('re')
    await settle()
    expect(window.location.hash).toBe(before)
    expect(app.get('[data-testid="copy-search-link"]').attributes('disabled')).toBeDefined()
    expect(app.get('[data-testid="share-problem"]').text()).toContain('previous valid search')
    expect(searchCalls()).toHaveLength(1)
    await app.get('[data-testid="response-search"]').setValue('deterministic builds')
    await settle()
    expect(readSharedSearch(window.location.hash)?.query).toBe('deterministic builds')
    expect(app.find('[data-testid="share-problem"]').exists()).toBe(false)
    expect(app.get('[data-testid="copy-search-link"]').attributes('disabled')).toBeUndefined()
  })

  it('cancels a queued URL edit on navigation and coalesces popstate/hashchange restoration', async () => {
    const app = start(`/${sharedSearchHash(fixture())}`)
    await settle()
    await app.get('[data-testid="response-search"]').setValue('Abandoned edit')
    const destination = sharedSearchHash({ query: 'Restored query', filters: { ...defaults(), languages: [{ id: 'c++', label: 'C++' }] } })
    await navigate(destination)
    await settle()
    expect(window.location.hash).toBe(destination)
    expect(app.get('[data-testid="response-search"]').element).toHaveProperty('value', 'Restored query')
    expect(searchCalls().map(url => url.searchParams.get('q'))).toEqual(['reproducible builds', 'Restored query'])
    await navigate(destination)
    await settle()
    expect(searchCalls()).toHaveLength(2)
  })

  it('flushes edited filters before switching views and restores them on history navigation', async () => {
    const app = start(`/${sharedSearchHash(fixture())}`)
    await settle()
    await app.get('[data-testid="response-search"]').setValue('Final edit')
    const replace = vi.spyOn(window.history, 'replaceState')
    await app.get('[data-testid="view-findings"]').trigger('click')
    const saved = replace.mock.calls.find(([, , url]) => String(url).includes('Final+edit'))?.[2]
    expect(saved).toBeDefined()
    await settle()
    expect(window.location.hash).toBe('#findings')
    await navigate(String(saved))
    await settle()
    expect(app.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(app.get('[data-testid="response-search"]').element).toHaveProperty('value', 'Final edit')
    expect(app.getComponent(FilterPanel).props('filters').criteria).toEqual([{ id: 'build_reproducible' }])
  })

  it('opens a Findings progress search and retains subsequent refinements across views', async () => {
    const app = start('/#findings/requirements')
    const selection: Selection = { query: '', filters: { ...defaults(), criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'], baselineLevel: 'none', metal: [296, 296] } }
    app.getComponent(FindingsStub).vm.$emit('responses', selection)
    await settle()
    const panel = app.getComponent(FilterPanel)
    expect(panel.props('filters')).toMatchObject({ responseGroup: null, metal: [296, 296], criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'], baselineLevel: 'none', includeEmpty: true })
    expect(readSharedSearch(window.location.hash)).toEqual(selection)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), statuses: ['Unmet'] })
    await flushPromises()
    await app.get('[data-testid="view-findings"]').trigger('click')
    await app.get('[data-testid="view-responses"]').trigger('click')
    await settle()
    expect(readSharedSearch(window.location.hash)?.filters).toMatchObject({ responseGroup: null, metal: [296, 296], statuses: ['Unmet'] })
  })

  it.each(['', '?share=1'])('supports legacy language and requirements links with page query %s', async query => {
    const language = { language: { id: 'c++', label: 'C++' }, level: 'silver' as const }
    const app = start(`/${query}${languageResponseHash(language)}`)
    await settle()
    expect(app.getComponent(FilterPanel).props('filters')).toMatchObject({ languages: [language.language], metal: [200, 299] })
    const group: ResponseGroup = { study: 'requirements', level: 'silver', remaining: 3, criterion: 'access_continuity', generation: 'b'.repeat(64) }
    await navigate(responseGroupHash(group))
    await settle()
    expect(readSharedSearch(window.location.hash)?.filters).toMatchObject({ responseGroup: group, criteria: [{ id: 'access_continuity' }], languages: [] })
  })

  it('leaves an exact response group when opening a standalone legacy language link with matching refinements', async () => {
    const group: ResponseGroup = { study: 'requirements', level: 'gold', remaining: 1, criterion: 'build_reproducible', generation: 'a'.repeat(64) }
    const language = { language: { id: 'c++', label: 'C++' }, level: 'gold' as const }
    const app = start(`/${responseGroupHash(group)}`)
    const panel = app.getComponent(FilterPanel)
    panel.vm.$emit('update:filters', { ...panel.props('filters'), languages: [language.language], metal: [300, 300] })
    await settle()
    await navigate(languageResponseHash(language))
    await settle()
    expect(panel.props('filters')).toEqual({ ...defaults(), languages: [language.language], metal: [300, 300] })
    expect(readSharedSearch(window.location.hash)?.filters.responseGroup).toBeNull()
  })

  it('blocks an invalid initial link without issuing a broad search and offers an explicit reset', async () => {
    const app = start('/#responses?search=1&q=reproducible+builds&gteq=200')
    await settle()
    expect(app.get('[data-testid="shared-search-error"]').text()).toContain('could not be opened')
    expect(searchCalls()).toHaveLength(0)
    expect(searchCalls('/api/count')).toHaveLength(0)
    expect(window.location.hash).toBe('#responses?search=1&q=reproducible+builds&gteq=200')
    await app.get('[data-testid="shared-search-error"] button').trigger('click')
    await settle()
    expect(app.find('[data-testid="shared-search-error"]').exists()).toBe(false)
    expect(readSharedSearch(window.location.hash)).toEqual({ query: '', filters: defaults() })
    expect(searchCalls()).toHaveLength(1)
  })

  it('clears old results on invalid navigation and recovers on a valid shared link', async () => {
    const app = start(`/${sharedSearchHash(fixture())}`)
    await settle()
    expect(app.find('[data-testid="response-card"]').exists()).toBe(true)
    await navigate('#responses?search=1&q=reproducible+builds&unexpected=ignored')
    await settle()
    expect(app.find('[data-testid="response-card"]').exists()).toBe(false)
    expect(app.find('[data-testid="results-summary"]').exists()).toBe(false)
    expect(searchCalls()).toHaveLength(1)
    expect(app.get('[data-testid="copy-search-link"]').attributes('disabled')).toBeDefined()
    await navigate(sharedSearchHash(fixture(false)))
    await settle()
    expect(app.find('[data-testid="shared-search-error"]').exists()).toBe(false)
    expect(app.find('[data-testid="response-card"]').exists()).toBe(true)
    expect(searchCalls()).toHaveLength(2)
  })

  it('copies a complete link without unrelated page parameters, and restores it in another app instance', async () => {
    const app = start(`/explorer/?share=1&unrelated=do-not-copy${sharedSearchHash(fixture())}`)
    await settle()
    await app.get('[data-testid="copy-search-link"]').trigger('click')
    await flushPromises()
    const copied = new URL(writeText.mock.calls[0]![0])
    expect(copied.origin).toBe(window.location.origin)
    expect(copied.pathname).toBe('/explorer/')
    expect(copied.search).toBe('')
    expect(window.location.search).toBe('?share=1&unrelated=do-not-copy')
    expect(readSharedSearch(copied.hash)).toEqual(fixture())
    expect(app.get('[data-testid="copy-search-link"]').text()).toBe('Link copied.')
    expect(app.get('[data-testid="share-search"] [role="status"]').text()).toBe('Link copied.')
    app.unmount()
    const fresh = start(copied.href)
    await settle()
    expect(fresh.get('[data-testid="response-search"]').element).toHaveProperty('value', 'reproducible builds')
    expect(fresh.getComponent(FilterPanel).props('filters')).toMatchObject(fixture().filters)
  })

  it.each(['Escape', 'close button'])('focuses the manual link after clipboard failure and returns focus when dismissed with %s', async dismiss => {
    writeText.mockRejectedValueOnce(new Error('Clipboard denied'))
    const app = start(`/${sharedSearchHash(fixture())}`)
    await settle()
    const copyButton = app.get('[data-testid="copy-search-link"]')
    await copyButton.trigger('click')
    await flushPromises()
    const field = app.get<HTMLInputElement>('[data-testid="share-manual-link"]')
    expect(field.element.readOnly).toBe(true)
    expect(readSharedSearch(new URL(field.element.value).hash)).toEqual(fixture())
    expect(document.activeElement).toBe(field.element)
    expect(field.element.selectionStart).toBe(0)
    expect(field.element.selectionEnd).toBe(field.element.value.length)
    expect(app.get('[data-testid="share-search"]').text()).not.toContain('Link copied.')
    if (dismiss === 'Escape') await field.trigger('keydown', { key: 'Escape' })
    else await app.get('button[aria-label="Close search link"]').trigger('click')
    expect(app.find('[data-testid="share-manual-link"]').exists()).toBe(false)
    expect(document.activeElement).toBe(copyButton.element)
  })

  it('cancels pending URL writes when the app unmounts', async () => {
    const app = start('/')
    await app.get('[data-testid="response-search"]').setValue('Unsaved selection')
    app.unmount()
    window.history.replaceState(null, '', '/elsewhere')
    await settle()
    expect(window.location.pathname).toBe('/elsewhere')
    expect(window.location.hash).toBe('')
  })
})

describe('copy feedback races', () => {
  it.each([false, true])('ignores an obsolete clipboard outcome (reject=%s)', async reject => {
    let finish!: () => void
    writeText.mockImplementationOnce(() => new Promise<void>((resolve, fail) => { finish = reject ? () => fail(new Error('Denied')) : resolve }))
    const wrapper = mount(ShareSearch, { props: { link: 'https://example.test/#old', disabled: false, problem: '' } })
    wrappers.push(wrapper)
    await wrapper.get('[data-testid="copy-search-link"]').trigger('click')
    await wrapper.setProps({ link: 'https://example.test/#new' })
    finish(); await flushPromises()
    expect(wrapper.text()).not.toContain('Link copied.')
    expect(wrapper.find('[data-testid="share-manual-link"]').exists()).toBe(false)
  })
})
