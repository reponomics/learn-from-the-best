import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import App from './App.vue'
import ProgressFilter from './components/ProgressFilter.vue'
import { filterGroups } from './filter-groups'
import type { Answer } from './types'

enableAutoUnmount(afterEach)
const resultCount = 42
const answer: Answer = { project_id: 234, project_name: 'VLC', repo_url: 'https://example.org/vlc', criterion: 'build_reproducible', status: 'Unmet', text: 'Build timestamps are useful.', track: 'metal', track_label: 'Metal', level: 'gold', level_label: 'Gold' }
const global = {
  stubs: {
    ElDialog: { props: ['modelValue'], emits: ['update:modelValue'], template: '<dialog v-if="modelValue" open><button aria-label="Close about" @click="$emit(\'update:modelValue\', false)">Close</button><slot /></dialog>' },
  },
}
let fetch: ReturnType<typeof vi.fn>
beforeEach(() => {
  window.history.replaceState(null, '', '/')
  vi.useFakeTimers()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  fetch = vi.fn(async (address: string) => {
    const url = new URL(address, 'https://example.test')
    if (url.pathname === '/api/dataset') return response({ acquired_at: '2026-11-30T00:00:00Z', acquisition_started_at: '2026-11-30T23:59:00Z', acquisition_completed_at: '2026-12-01T00:10:00Z', checked_at: '2026-12-02T00:30:00+02:00' })
    if (url.pathname === '/api/projects') return response({ projects: [{ id: 234, name: 'VLC', repo_url: 'https://example.org/vlc' }] })
    if (url.pathname === '/api/criteria') return response({ criteria: [{ id: 'build_reproducible', description: 'Reproducible builds' }] })
    if (url.pathname === '/api/criterion') return response({ variants: [{ level: 'gold', description: 'The project MUST have a reproducible build.' }] })
    if (url.pathname === '/api/project-search') return response({ projects: [{ id: 234, name: 'VLC', evidence: [answer] }], has_more: false, next_after: 234, query_ms: 1 })
    if (url.pathname.endsWith('count')) return response({ total: resultCount })
    return response({ rows: [answer], has_more: false, next_after: 1, query_ms: 1 })
  })
  vi.stubGlobal('fetch', fetch)
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); window.history.replaceState(null, '', '/') })
function response(value: object) { return { ok: true, json: async () => value } }
async function settle() { await vi.advanceTimersByTimeAsync(180); await flushPromises() }

describe('explorer workflows', () => {
  it('runs an example search within the selected filters', async () => {
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="filter-language-tab"]').trigger('click')
    await wrapper.get('[data-testid="filter-language-python"]').trigger('click')
    await wrapper.get('[data-testid="search-topic-code-review"]').trigger('click')
    await settle()
    expect(wrapper.get('[data-testid="response-search"]').element).toHaveProperty('value', 'code review')
    const url = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test')
    expect(url.searchParams.get('q')).toBe('code review')
    expect(url.searchParams.get('language')).toBe('python')
  })

  it.each(['close button', 'Escape', 'outside click'])('closes the real About dialog with %s and restores focus', async method => {
    const host = document.createElement('div')
    document.body.append(host)
    const wrapper = mount(App, { attachTo: host, global: { stubs: { transition: false } } })
    const page = new DOMWrapper(document.body)
    try {
      const launcher = wrapper.get<HTMLButtonElement>('[data-testid="about-open"]')
      launcher.element.focus()
      await launcher.trigger('click')
      await settle()
      const dialog = page.get('[role="dialog"][aria-label="About the data"]')
      expect(dialog.attributes('aria-modal')).toBe('true')
      expect(dialog.element.contains(document.activeElement)).toBe(true)
      expect(dialog.get('[data-testid="about-details"]').text()).toContain('OpenSSF Best Practices badge contributors')
      if (method === 'close button') await dialog.get('button[aria-label="Close this dialog"]').trigger('click')
      else if (method === 'Escape') await dialog.trigger('keydown', { key: 'Escape', code: 'Escape' })
      else {
        await dialog.trigger('mousedown')
        await dialog.trigger('mouseup')
        await dialog.trigger('click')
      }
      await settle()
      expect(launcher.attributes('aria-expanded')).toBe('false')
      expect(document.activeElement).toBe(launcher.element)
    } finally {
      wrapper.unmount()
      host.remove()
    }
  })

  it.each([
    { count: 0, projects: false, label: '0 responses | 0 projects' },
    { count: 1, projects: false, label: '1 response | 1 project' },
    { count: 2, projects: false, label: '2 responses | 2 projects' },
  ])('labels the result count as $label', async ({ count, label }) => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => new URL(address, 'https://example.test').pathname.endsWith('count')
      ? Promise.resolve(response({ total: count, projects_total: count })) : original(address))
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="response-search"]').setValue('timestamps')
    await settle()
    expect(wrapper.get('[data-testid="results-heading"]').text()).toBe(label)
  })

  it('starts with one search field and visible attribution, with detailed provenance in About', async () => {
    const wrapper = mount(App, { global })
    await flushPromises()
    expect(wrapper.findAll('input[type="search"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="filter-tabs"]').findAll('[role="tab"]')).toHaveLength(filterGroups.length)
    expect(['responses', 'findings'].map(view => wrapper.get(`[id="tab-${view}"]`).attributes('role'))).toEqual(['tab', 'tab'])
    expect(wrapper.get('[data-testid="data-attribution"]').text()).toContain('OpenSSF Best Practices badge contributors')
    expect(wrapper.get('[data-testid="search-retrieval"]').text()).toContain('1 Dec 2026, 00:10:00 UTC')
    expect(wrapper.get('[data-testid="data-attribution"] a[href="https://creativecommons.org/licenses/by/3.0/"]').text()).toBe('CC BY 3.0')
    expect(wrapper.get('[data-testid="data-attribution"] a[href="/licenses/CDLA-Permissive-2.0/LICENSE.txt"]').text()).toBe('CDLA-Permissive-2.0')
    await wrapper.get('[data-testid="about-open"]').trigger('click')
    expect(wrapper.find('[data-testid="about-dialog"] a[href="https://creativecommons.org/licenses/by/3.0/"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="about-dialog"]').isVisible()).toBe(true)
    expect(wrapper.get('[data-testid="about-dialog"] a[href="/licenses/best-practices/LICENSE.txt"]').text()).toBe('MIT license')
    expect(wrapper.get('[aria-label="Data retrieval times"]').text()).toContain('30 Nov 2026, 23:59:00 UTC')
    expect(wrapper.get('[aria-label="Data retrieval times"]').text()).toContain('1 Dec 2026, 00:10:00 UTC')
    await wrapper.get('[aria-label="Close about"]').trigger('click')
    expect(wrapper.find('[data-testid="about-dialog"]').exists()).toBe(false)
    await settle()
    const initialSearch = fetch.mock.calls.find(([url]) => url.startsWith('/api/search?'))![0]
    expect(Object.fromEntries(new URL(initialSearch, 'https://example.test').searchParams)).toEqual({ after: '0', q: '', include_empty: '1', track: 'all' })
  })

  it.each([{}, { checked_at: '2026-12-01T00:00:00Z' }, { acquisition_completed_at: 'not a date' }])('keeps attribution honest when metadata is %j', async metadata => {
    fetch.mockResolvedValueOnce(response(metadata))
    const wrapper = mount(App, { global })
    await flushPromises()
    expect(wrapper.get('[data-testid="data-attribution"]').text()).toContain('Retrieval time not recorded')
    await wrapper.get('[data-testid="about-open"]').trigger('click')
    expect(['retrieval-start', 'retrieval-end'].map(id => wrapper.get(`[data-testid="${id}"]`).text())).toEqual(['Not recorded', 'Not recorded'])
  })

  it('keeps search available when the dataset metadata request fails', async () => {
    fetch.mockRejectedValueOnce(new Error('Metadata unavailable'))
    const wrapper = mount(App, { global })
    await flushPromises()
    expect(wrapper.get('[data-testid="data-attribution"]').text()).toContain('Retrieval time not recorded')
    await wrapper.get('[data-testid="response-search"]').setValue('timestamps')
    await settle()
    expect(wrapper.text()).toContain(`${resultCount} responses`)
  })

  it('provides an accessible retry when the initial unfiltered browse fails', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    let failed = false
    fetch.mockImplementation((address: string) => {
      if (address.startsWith('/api/search?') && !failed) {
        failed = true
        return Promise.reject(new Error('Browse unavailable'))
      }
      return original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    expect(wrapper.get('[data-testid="results-error"]').text()).toContain('Browse unavailable')
    const retry = wrapper.get('[data-testid="results-retry"]')
    expect(retry.element.tagName).toBe('BUTTON')
    expect(retry.text()).toBe('Retry search')
    await retry.trigger('click'); await settle()
    expect(wrapper.find('[data-testid="results-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="results-heading"]').text()).toContain(resultCount.toString())
  })

  it('selects a project through keyboard suggestions and browses with blank text in catalog groups', async () => {
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="filter-project-tab"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="lookup-projects"]').setValue('vlc')
    await settle()
    await wrapper.get('[data-testid="lookup-projects"]').trigger('keydown', { key: 'ArrowDown' })
    await wrapper.get('[data-testid="lookup-projects"]').trigger('keydown', { key: 'Enter' })
    await settle()
    const url = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test')
    expect(url.searchParams.get('project')).toBe(String(answer.project_id))
    expect(url.searchParams.get('q')).toBe('')
    expect(wrapper.get('[data-testid="response-search"]').element).toHaveProperty('value', '')
    expect(wrapper.text()).toContain(`${resultCount} responses`)
    expect(wrapper.get('[data-testid="response-group-heading"]').text()).toBe('Metal · Gold')
    await wrapper.get('[data-testid="criterion-details"] [data-testid="disclosure-toggle"]').trigger('click')

    await flushPromises()
    expect(wrapper.text()).toContain('MUST have a reproducible build')
  })

  it('applies Received points to results, counts, and shared links alongside answer status', async () => {
    const wrapper = mount(App, { global })
    const paramsFor = (path: string) => new URL(fetch.mock.calls.filter(([url]) => url.startsWith(path)).at(-1)![0], 'https://example.test').searchParams
    await settle()
    await wrapper.get('[data-testid="filter-status-tab"]').trigger('click')
    await wrapper.get('[data-testid="filter-status-met"] input').setValue(true)
    await wrapper.get('[data-testid="filter-received-points"] [data-value="no"]').trigger('click')
    await settle()
    for (const params of [paramsFor('/api/search?'), paramsFor('/api/count?'), new URLSearchParams(window.location.hash.slice('#responses?'.length))]) {
      expect(params.get('received_points')).toBe('0')
      expect(params.getAll('status')).toEqual(['Met'])
      expect(params.get('include_empty')).toBe('1')
    }
    await wrapper.get('[data-testid="filter-received-points"] [data-value="yes"]').trigger('click')
    await settle()
    for (const params of [paramsFor('/api/search?'), paramsFor('/api/count?')]) expect(params.get('received_points')).toBe('1')
    await wrapper.get('[data-testid="filters-clear-all"]').trigger('click')
    await settle()
    for (const params of [paramsFor('/api/search?'), paramsFor('/api/count?')]) {
      expect(params.has('received_points')).toBe(false)
      expect(params.has('status')).toBe(false)
    }
    wrapper.unmount()
  })

  it('keeps advanced controls, search requests, shared URLs, and focus in sync through real interactions', async () => {
    const host = document.createElement('div')
    document.body.append(host)
    const wrapper = mount(App, { attachTo: host, global })
    const requestParams = () => new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test').searchParams
    const sharedParams = () => new URLSearchParams(window.location.hash.slice('#responses?'.length))
    try {
      await settle()
      const input = wrapper.get('[data-testid="response-search"]')
      expect(input.element).toHaveProperty('disabled', false)
      expect(requestParams().get('include_empty')).toBe('1')
      const summary = wrapper.get('[data-testid="advanced-filters"] summary')
      await summary.trigger('click')
      expect(wrapper.get<HTMLDetailsElement>('[data-testid="advanced-filters"] details').element.open).toBe(true)
      await input.setValue('timestamps')
      const noJustification = wrapper.get('[data-testid="advanced-justification_present"] button[data-value="no"]')
      expect(noJustification.isVisible()).toBe(true)
      await noJustification.trigger('click')
      await settle()
      expect(input.element).toHaveProperty('value', '')
      expect(input.element).toHaveProperty('disabled', false)
      for (const params of [requestParams(), sharedParams()]) {
        expect(params.get('q')).toBe('')
        expect(params.get('justification_present')).toBe('0')
      }
      await input.setValue('review')
      await settle()
      expect(noJustification.attributes('aria-pressed')).toBe('false')
      for (const params of [requestParams(), sharedParams()]) {
        expect(params.get('q')).toBe('review')
        expect(params.has('justification_present')).toBe(false)
      }
      await wrapper.get('[data-testid="advanced-met_url_required"] button[data-value="yes"]').trigger('click')
      await settle()
      for (const params of [requestParams(), sharedParams()]) {
        expect(params.get('met_url_required')).toBe('1')
        expect(params.get('met_justification_required')).toBe('1')
      }
      const clear = wrapper.get<HTMLButtonElement>('[data-testid="advanced-clear"]')
      clear.element.focus()
      await clear.trigger('click')
      await settle()
      expect(wrapper.find('[data-testid="advanced-clear"]').exists()).toBe(false)
      expect(document.activeElement).toBe(summary.element)
      for (const params of [requestParams(), sharedParams()]) {
        expect(params.get('q')).toBe('review')
        expect(params.has('met_url_required')).toBe(false)
        expect(params.has('met_justification_required')).toBe(false)
      }
    } finally {
      wrapper.unmount()
      host.remove()
    }
  })

  it('keeps score and project filters on response cards and filters criteria without changing result type', async () => {
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="filter-score-tab"]').trigger('click')
    wrapper.getComponent(ProgressFilter).vm.$emit('update:modelValue', [300, 300])
    await wrapper.get('[data-testid="filter-project-tab"]').trigger('click')
    expect(wrapper.find('[data-testid="filter-projects-only"]').exists()).toBe(false)
    await settle()
    await wrapper.get('[data-testid="response-filter-project"]').trigger('click')
    await settle()
    await wrapper.get('[data-testid="response-filter-criterion"]').trigger('click')
    await settle()
    const last = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test')
    expect(Object.fromEntries(last.searchParams)).toEqual({ after: '0', q: '', include_empty: '1', track: 'all', gteq: '300', lteq: '300', project: String(answer.project_id), criterion: answer.criterion })
    expect(fetch.mock.calls.some(([url]) => url.startsWith('/api/project-search?'))).toBe(false)
    expect(wrapper.find('[data-testid="project-card"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="response-card"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('Whole assessment')
  })

  it('sends all chosen projects, criteria, and languages together and removes only the chosen project', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => {
      const url = new URL(address, 'https://example.test')
      if (url.pathname === '/api/projects') return Promise.resolve(response({ projects: [{ id: 234, name: 'VLC' }, { id: 63, name: 'curl' }] }))
      if (url.pathname === '/api/criteria') return Promise.resolve(response({ criteria: [{ id: 'build_reproducible' }, { id: 'test' }] }))
      return original(address)
    })
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="response-search"]').setValue('timestamps')
    for (const [tab, target, ids, term] of [['project', 'projects', ['234', '63'], 'project'], ['criterion', 'criteria', ['build_reproducible', 'test'], 'test']] as const) {
      await wrapper.get(`[data-testid="filter-${tab}-tab"]`).trigger('click')
      for (const id of ids) {
        await wrapper.get(`[data-testid="lookup-${target}"]`).setValue(term)
        await settle()
        await new DOMWrapper(document.body).get(`[data-testid="lookup-${target}-option-${id}"]`).trigger('click')
      }
    }
    await wrapper.get('[data-testid="filter-language-tab"]').trigger('click')
    await wrapper.get('[data-testid="filter-language-rust"]').trigger('click')
    await wrapper.get('[data-testid="filter-language-python"]').trigger('click')
    await settle()
    const last = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test')
    expect(last.searchParams.getAll('project')).toEqual(['234', '63'])
    expect(last.searchParams.getAll('criterion')).toEqual(['build_reproducible', 'test'])
    expect(last.searchParams.getAll('language')).toEqual(['rust', 'python'])
    expect(last.searchParams.get('q')).toBe('timestamps')
    expect(wrapper.find('[data-testid="project-card"]').exists()).toBe(false)
    await wrapper.get('[data-testid="filter-project-tab"]').trigger('click')
    await wrapper.get('[data-testid="filter-project-remove-234"]').trigger('click')
    await settle()
    const removed = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test')
    expect(removed.searchParams.getAll('project')).toEqual(['63'])
    expect(removed.searchParams.getAll('criterion')).toEqual(['build_reproducible', 'test'])
    expect(removed.searchParams.getAll('language')).toEqual(['rust', 'python'])
    expect(removed.searchParams.get('q')).toBe('timestamps')
  })

  it('scopes Clear to its filter group and Clear all to filters while preserving response text', async () => {
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="response-search"]').setValue('timestamps')
    await settle()
    expect(wrapper.get<HTMLButtonElement>('[data-testid="filters-clear-all"]').element.disabled).toBe(true)
    await wrapper.get('[data-testid="response-filter-project"]').trigger('click')
    await wrapper.get('[data-testid="filter-score-tab"]').trigger('click')
    wrapper.getComponent(ProgressFilter).vm.$emit('update:modelValue', [300, 300])
    await settle()
    const request = fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0]
    const params = new URL(request, 'https://example.test').searchParams
    expect(params.get('gteq')).toBe('300')
    expect(params.get('lteq')).toBe('300')
    await wrapper.get('[data-testid="filter-score-clear"]').trigger('click')
    await settle()
    const groupCleared = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test').searchParams
    expect(groupCleared.get('q')).toBe('timestamps')
    expect(groupCleared.get('project')).toBe(String(answer.project_id))
    expect(groupCleared.has('gteq')).toBe(false)
    wrapper.getComponent(ProgressFilter).vm.$emit('update:modelValue', [300, 300])
    await settle()
    await wrapper.get('[data-testid="filters-clear-all"]').trigger('click')
    await settle()
    expect(wrapper.get('[data-testid="response-search"]').element).toHaveProperty('value', 'timestamps')
    expect(wrapper.get<HTMLButtonElement>('[data-testid="filters-clear-all"]').element.disabled).toBe(true)
    const cleared = new URL(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?')).at(-1)![0], 'https://example.test').searchParams
    expect(Object.fromEntries(cleared)).toEqual({ after: '0', q: 'timestamps', include_empty: '1', track: 'all' })
  })

  it('shows a count loading state until the total arrives and appends the next page', async () => {
    let finishSearch!: (value: ReturnType<typeof response>) => void
    let finishCount!: (value: ReturnType<typeof response>) => void
    const firstPage = new Promise<ReturnType<typeof response>>(resolve => { finishSearch = resolve })
    const count = new Promise<ReturnType<typeof response>>(resolve => { finishCount = resolve })
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    const second = { ...answer, project_id: 235, project_name: 'Second project' }
    fetch.mockImplementation((address: string) => {
      const url = new URL(address, 'https://example.test')
      if (url.pathname === '/api/search') return url.searchParams.get('after') === '1'
        ? Promise.resolve(response({ rows: [second], has_more: false, next_after: 2, query_ms: 1 })) : firstPage
      if (url.pathname === '/api/count') return count
      return original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    expect(wrapper.get('[data-testid="results-heading"]').text()).toContain('Searching assessments')
    expect(wrapper.get('[data-testid="search-results"]').attributes('aria-busy')).toBe('true')
    expect(wrapper.get('[data-testid="results-loading"]').attributes('aria-hidden')).toBe('true')
    finishSearch(response({ rows: [answer], has_more: true, next_after: 1, query_ms: 1 }))
    await flushPromises()
    expect(wrapper.get('[data-testid="results-heading"]').text()).toBe('Counting...')
    expect(wrapper.get('[data-testid="results-activity"]').text()).toBe('Counting...')
    expect(wrapper.get('[data-testid="results-summary"]').attributes('aria-busy')).toBe('true')
    expect(wrapper.get('[data-testid="results-heading"]').text()).not.toMatch(/loaded|\d/i)
    expect(wrapper.text()).toContain(answer.text)
    finishCount(response({ total: 2, projects_total: 2 }))
    await flushPromises()
    expect(wrapper.get('[data-testid="results-heading"]').text()).toBe('2 responses | 2 projects')
    expect(wrapper.get('[data-testid="results-summary"]').attributes('aria-busy')).toBe('false')
    expect(wrapper.find('[data-testid="results-activity"]').exists()).toBe(false)
    await wrapper.get('[data-testid="results-load-more"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain(answer.project_name)
    expect(wrapper.text()).toContain(second.project_name)
    expect(wrapper.find('[data-testid="results-load-more"]').exists()).toBe(false)
    expect(fetch.mock.calls.filter(([url]) => url.startsWith('/api/count?'))).toHaveLength(1)
  })

  it('retries a failed count without replacing successfully loaded results', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    let failCount = true
    fetch.mockImplementation((address: string) => {
      if (address.startsWith('/api/count?') && failCount) return Promise.resolve({ ...response({ error: 'Search could not complete. Try a more specific substring.' }), ok: false, status: 503 })
      if (address.startsWith('/api/search?')) return Promise.resolve(response({ rows: [answer], has_more: true, next_after: 1, query_ms: 1 }))
      return original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    const note = wrapper.get('[data-testid="results-summary"] [data-testid="results-count-error"]')
    expect(note.isVisible()).toBe(true)
    expect(note.text()).toContain('Showing 1 response · Total unavailable')
    expect(note.classes()).not.toContain('message')
    expect(wrapper.find('[data-testid="results-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="results-summary"]').attributes('aria-busy')).toBe('false')
    expect(wrapper.get<HTMLButtonElement>('[data-testid="results-load-more"]').element.disabled).toBe(false)
    expect(wrapper.text()).toContain(answer.text)
    expect(wrapper.find('[data-testid="results-activity"]').exists()).toBe(false)
    failCount = false
    await wrapper.get('[data-testid="results-retry-count"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="results-count-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="results-heading"]').text()).toBe(`${resultCount} responses`)
    expect(fetch.mock.calls.filter(([url]) => url.startsWith('/api/search?'))).toHaveLength(1)
  })

  it('preserves visible results when a replacement query fails', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => {
      const url = new URL(address, 'https://example.test')
      return url.pathname === '/api/search' && url.searchParams.get('q') === 'failure'
        ? Promise.reject(new Error('Search temporarily unavailable')) : original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    await wrapper.get('[data-testid="response-search"]').setValue('failure')
    expect(wrapper.get('[data-testid="results-activity"]').text()).toBe('Updating results…')
    await settle()
    expect(wrapper.get('[data-testid="results-error"]').text()).toContain('Search temporarily unavailable')
    expect(wrapper.text()).toContain(answer.text)
    expect(wrapper.find('[data-testid="results-activity"]').exists()).toBe(false)
  })

  it('hides an old count notice while a replacement search is pending or fails', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => {
      const url = new URL(address, 'https://example.test')
      if (url.pathname === '/api/count') return Promise.reject(new Error('Count unavailable'))
      if (url.pathname === '/api/search' && url.searchParams.get('q') === 'failure') return Promise.reject(new Error('Search temporarily unavailable'))
      return original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    expect(wrapper.get('[data-testid="results-count-error"]').isVisible()).toBe(true)
    await wrapper.get('[data-testid="response-search"]').setValue('failure')
    expect(wrapper.find('[data-testid="results-count-error"]').exists()).toBe(false)
    await settle()
    expect(wrapper.find('[data-testid="results-count-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="results-error"]').attributes('role')).toBe('alert')
    expect(wrapper.get('[data-testid="results-error"]').text()).toContain('Search temporarily unavailable')
    expect(wrapper.text()).toContain(answer.text)
  })

  it('keeps an empty result page clear when its count is unavailable', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => {
      if (address.startsWith('/api/count?')) return Promise.reject(new Error('Count unavailable'))
      if (address.startsWith('/api/search?')) return Promise.resolve(response({ rows: [], has_more: false, next_after: 0, query_ms: 1 }))
      return original(address)
    })
    const wrapper = mount(App, { global })
    await settle()
    expect(wrapper.get('[data-testid="results-count-error"]').text()).toContain('Showing 0 responses · Total unavailable')
    expect(wrapper.get('[data-testid="results-empty"]').isVisible()).toBe(true)
    expect(wrapper.find('[data-testid="results-error"]').exists()).toBe(false)
  })

  it('resets an empty search and returns to browsing assessments', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    fetch.mockImplementation((address: string) => {
      const url = new URL(address, 'https://example.test')
      if (url.searchParams.get('q') !== 'absent') return original(address)
      return Promise.resolve(response(url.pathname === '/api/count'
        ? { total: 0, projects_total: 0 } : { rows: [], has_more: false, next_after: 0, query_ms: 1 }))
    })
    const wrapper = mount(App, { global })
    await wrapper.get('[data-testid="response-search"]').setValue('absent')
    await settle()
    expect(wrapper.get('[data-testid="results-empty"]').isVisible()).toBe(true)
    await wrapper.get('[data-testid="results-reset"]').trigger('click')
    await settle()
    expect(wrapper.get('[data-testid="response-search"]').element).toHaveProperty('value', '')
    expect(wrapper.find('[data-testid="results-empty"]').exists()).toBe(false)
    expect(wrapper.text()).toContain(answer.text)
  })

  it('groups adjacent assessment responses once and labels uncatalogued criteria', async () => {
    const original = fetch.getMockImplementation() as (address: string) => Promise<ReturnType<typeof response>>
    const rows: Answer[] = [answer, { ...answer, criterion: 'test', text: 'A second Gold response.' },
      { ...answer, criterion: 'custom', text: 'An uncatalogued response.', track: 'metal', track_label: '', level: undefined, level_label: undefined }]
    fetch.mockImplementation((address: string) => address.startsWith('/api/search?')
      ? Promise.resolve(response({ rows, has_more: false, next_after: 3, query_ms: 1 })) : original(address))
    const wrapper = mount(App, { global })
    await settle()
    await wrapper.findAll('[data-testid="response-filter-project"]')[0]!.trigger('click')
    await settle()
    expect(wrapper.findAll('[data-testid="response-group-heading"]').map(heading => heading.text())).toEqual(['Metal · Gold', 'metal · Other criteria'])
    expect(wrapper.text()).toContain('A second Gold response.')
    expect(wrapper.text()).toContain('An uncatalogued response.')
  })
})
