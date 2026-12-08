import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref, type EffectScope } from 'vue'
import { defaults } from './search'
import { useSearch } from './useSearch'
import type { Answer, Page, Selection } from './types'

interface PendingRequest { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
let requests: PendingRequest[]
let scopes: EffectScope[]
const answer = (id: number): Answer => ({ id, project_id: id, project_name: `Project ${id}`, criterion: 'license', text: `Answer ${id}`, status: 'Met', track: 'metal' })
const page = (id: number, more = false): Page => ({ rows: [answer(id)], has_more: more, next_after: id, query_ms: 1.5 })
const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); await nextTick() }
function start(value: Partial<Selection> = {}) {
  const selection = ref<Selection>({ query: 'license', filters: defaults(), ...value })
  const scope = effectScope(); scopes.push(scope)
  const state = scope.run(() => useSearch(selection))!
  return { selection, state, scope }
}
async function beginSearch() { await nextTick(); await vi.advanceTimersByTimeAsync(150) }
async function respond(index: number, data: unknown) { requests[index]!.resolve({ ok: true, json: async () => data }); await flush() }

beforeEach(() => {
  vi.useFakeTimers(); requests = []; scopes = []
  vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => {
    requests.push({ url, signal: options.signal, resolve, reject })
  })))
})
afterEach(() => { scopes.forEach(scope => scope.stop()); vi.useRealTimers(); vi.unstubAllGlobals() })

describe('search lifecycle', () => {
  it('blocks an invalid shared link, aborts pending pages, and ignores late results', async () => {
    const enabled = ref(false), selection = ref<Selection>({ query: 'reproducible builds', filters: defaults() })
    const scope = effectScope(); scopes.push(scope)
    const state = scope.run(() => useSearch(selection, enabled))!
    await beginSearch()
    expect(requests).toHaveLength(0)
    expect(state.pending.value).toBe(false)
    enabled.value = true; await beginSearch()
    expect(requests).toHaveLength(1)
    enabled.value = false; await flush()
    expect(requests[0]!.signal?.aborted).toBe(true)
    expect(state.busy.value).toBe(false)
    await respond(0, page(1, true))
    expect(state.rows.value).toEqual([])
    expect(state.displayed.value).toBeNull()
    expect(requests).toHaveLength(1)
    state.more(); state.retry(); state.retryCount()
    expect(requests).toHaveLength(1)
  })

  it.each([false, true])('clears previous results and ignores outstanding counts when a link is blocked (projects=%s)', async isProjects => {
    const enabled = ref(true), filters = defaults()
    if (isProjects) filters.conditions = [{ criterion: 'license', status: 'Met' }]
    const selection = ref<Selection>({ query: '', filters })
    const scope = effectScope(); scopes.push(scope)
    const state = scope.run(() => useSearch(selection, enabled))!
    await beginSearch()
    await respond(0, isProjects ? { projects: [{ id: 1, name: 'One' }], has_more: true, next_after: 1 } : page(1, true))
    enabled.value = false; await flush()
    expect(requests[1]!.signal?.aborted).toBe(true)
    await respond(1, { total: 100, projects_total: 99 })
    expect(state.rows.value).toEqual([])
    expect(state.projects.value).toEqual([])
    expect(state.total.value).toBeNull()
    expect(state.projectsTotal.value).toBeNull()
    expect(state.hasMore.value).toBe(false)
    expect(state.countError.value).toBe(false)
    enabled.value = true; await beginSearch()
    expect(requests).toHaveLength(3)
  })

  it('retains multiple facets and global justification mode in page, count and cursor requests', async () => {
    const filters = { ...defaults(), includeEmpty: true,
      projects: [{ id: 1, name: 'One' }, { id: 2, name: 'Two' }],
      criteria: [{ id: 'license' }, { id: 'build_reproducible' }],
      languages: [{ id: 'c', label: 'C' }, { id: 'python', label: 'Python' }],
    }
    const { state } = start({ query: '', filters })
    await beginSearch(); await respond(0, page(1, true)); await respond(1, { total: 3 })
    state.more()
    expect(requests).toHaveLength(3)
    for (const [index, request] of requests.entries()) {
      const url = new URL(request.url, 'https://example.test')
      expect(url.pathname).toBe(index === 1 ? '/api/count' : '/api/search')
      expect(url.searchParams.getAll('project')).toEqual(['1', '2'])
      expect(url.searchParams.getAll('criterion')).toEqual(['license', 'build_reproducible'])
      expect(url.searchParams.getAll('language')).toEqual(['c', 'python'])
      expect(url.searchParams.get('include_empty')).toBe('1')
      expect(url.searchParams.get('q')).toBe('')
      expect(url.searchParams.get('after')).toBe(index === 2 ? '1' : '0')
    }
    await respond(2, page(2))
    expect(state.rows.value.map(row => row.id)).toEqual([1, 2])
  })

  it('debounces requests and renders a page before the full count is available', async () => {
    const { selection, state } = start()
    await vi.advanceTimersByTimeAsync(100)
    expect(requests).toHaveLength(0)
    selection.value.query = 'sanitizer'; await nextTick()
    await vi.advanceTimersByTimeAsync(149)
    expect(requests).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(requests).toHaveLength(1)
    expect(requests[0]!.url).toContain('q=sanitizer')
    expect(state.busy.value).toBe(true)
    await respond(0, page(1))
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.busy.value).toBe(false)
    expect(state.total.value).toBeNull()
    expect(requests[1]!.url).toContain('/api/count?')
    await respond(1, { total: 14628, projects_total: 420 })
    expect(state.projectsTotal.value).toBe(420)
    expect(state.total.value).toBe(14628)
    expect(state.queryMs.value).toBe(1.5)
  })

  it('preserves the displayed page during a refresh and prevents stale rows and counts replacing it', async () => {
    const { selection, state } = start()
    await beginSearch(); await respond(0, page(1, true))
    selection.value.query = 'second'; await beginSearch()
    expect(requests[0]!.signal?.aborted).toBe(true)
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.pending.value).toBe(true)
    await respond(1, { total: 999, projects_total: 999 })
    expect(state.projectsTotal.value).toBeNull()
    expect(state.total.value).toBeNull()
    selection.value.query = 'third'; await beginSearch()
    await respond(2, page(2))
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.busy.value).toBe(true)
    await respond(3, page(3))
    await respond(4, { total: 3, projects_total: 2 })
    expect(state.projectsTotal.value).toBe(2)
    expect(state.rows.value).toEqual([answer(3)])
    expect(state.total.value).toBe(3)
    expect(state.displayed.value?.query).toBe('third')
  })

  it('appends using the opaque cursor and refuses duplicate pagination while pending', async () => {
    const { selection, state } = start()
    state.more(); expect(requests).toHaveLength(0)
    await beginSearch(); await respond(0, page(300, true)); await respond(1, { total: 31, projects_total: 12 })
    state.more(); state.more()
    expect(requests).toHaveLength(3)
    expect(requests[2]!.url).toContain('after=300')
    await respond(2, page(470))
    expect(state.rows.value.map(row => row.id)).toEqual([300, 470])
    expect(state.total.value).toBe(31)
    expect(state.projectsTotal.value).toBe(12)
    expect(state.hasMore.value).toBe(false)
    state.more(); expect(requests).toHaveLength(3)
    selection.value.query = 'next'; await nextTick(); state.more()
    expect(requests).toHaveLength(3)
  })

  it('keeps successful rows when the count fails and can retry the count independently', async () => {
    const { state } = start()
    state.retryCount(); expect(requests).toHaveLength(0)
    await beginSearch(); await respond(0, page(1))
    requests[1]!.reject(new Error('Count unavailable')); await flush()
    expect(state.countError.value).toBe(true)
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.error.value).toBe('')
    state.retryCount()
    expect(requests[2]!.url).toContain('/api/count?')
    expect(state.countError.value).toBe(false)
    await respond(2, { total: 27, projects_total: 5 })
    expect(state.projectsTotal.value).toBe(5)
    expect(state.total.value).toBe(27)
  })

  it.each([false, true])('retries a failed later page without losing its cursor or duplicating results (projects=%s)', async isProjects => {
    const filters = defaults()
    if (isProjects) filters.conditions = [{ criterion: 'license', status: 'Met' }]
    const { state } = start({ query: '', filters })
    const firstCursor = 317, finalCursor = 829
    const resultPage = (id: number, hasMore: boolean): Page => isProjects
      ? { projects: [{ id, name: `Project ${id}`, evidence: [] }], has_more: hasMore, next_after: id, query_ms: 1 }
      : page(id, hasMore)
    await beginSearch(); await respond(0, resultPage(firstCursor, true)); await respond(1, { total: 2 })
    state.more()
    const failedUrl = requests[2]!.url
    requests[2]!.reject(new Error('Temporarily unavailable')); await flush()
    expect(state.hasMore.value).toBe(true)
    expect(state.canRetry.value).toBe(true)
    expect(state.pending.value).toBe(false)
    expect(isProjects ? state.projects.value.map(row => row.id) : state.rows.value.map(row => row.id)).toEqual([firstCursor])
    state.retry(); state.retry(); state.more()
    expect(requests).toHaveLength(4)
    expect(requests[3]!.url).toBe(failedUrl)
    expect(state.canRetry.value).toBe(false)
    await respond(3, resultPage(finalCursor, false))
    expect(isProjects ? state.projects.value.map(row => row.id) : state.rows.value.map(row => row.id)).toEqual([firstCursor, finalCursor])
    expect(state.error.value).toBe('')
    expect(state.hasMore.value).toBe(false)
    expect(state.total.value).toBe(2)
    state.retry(); expect(requests).toHaveLength(4)
  })

  it('retries an initial failed request while the selection is still pending', async () => {
    const { state } = start()
    state.retry(); expect(requests).toHaveLength(0)
    await beginSearch()
    requests[0]!.reject(new Error('Offline')); await flush()
    expect(state.pending.value).toBe(true)
    expect(state.canRetry.value).toBe(true)
    state.retry(); state.retry()
    expect(requests).toHaveLength(2)
    expect(requests[1]!.url).toBe(requests[0]!.url)
    await respond(1, page(47)); await respond(2, { total: 1 })
    expect(state.pending.value).toBe(false)
    expect(state.canRetry.value).toBe(false)
    expect(state.rows.value).toEqual([answer(47)])
  })

  it('discards failed-page retries when the selection changes and ignores an obsolete retry response', async () => {
    const { state, selection } = start()
    await beginSearch(); await respond(0, page(31, true)); await respond(1, { total: 2 })
    state.more(); requests[2]!.reject(new Error('Offline')); await flush()
    state.retry()
    selection.value.query = 'updated query'; await nextTick()
    expect(state.canRetry.value).toBe(false)
    state.retry(); state.more(); expect(requests).toHaveLength(4)
    await beginSearch(); await respond(4, page(79)); await respond(5, { total: 1 })
    await respond(3, page(68))
    expect(state.rows.value).toEqual([answer(79)])
    expect(state.displayed.value?.query).toBe(selection.value.query)
    expect(state.error.value).toBe('')
    expect(state.canRetry.value).toBe(false)
  })

  it('retains previous results on invalid input and makes no invalid request', async () => {
    const { selection, state } = start()
    await beginSearch(); await respond(0, page(1)); await respond(1, { total: 1 })
    selection.value.query = 'ab'; await beginSearch()
    expect(requests).toHaveLength(2)
    expect(state.error.value).toContain('at least 3')
    expect(state.rows.value).toEqual([answer(1)])
    state.more(); state.retryCount()
    expect(requests).toHaveLength(2)
  })

  it('browses the first page and count with no query or filters', async () => {
    const { state } = start({ query: '' })
    await beginSearch()
    expect(new URL(requests[0]!.url, 'https://example.test').searchParams.get('q')).toBe('')
    await respond(0, page(1, true)); await respond(1, { total: 44 })
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.total.value).toBe(44)
    expect(state.error.value).toBe('')
    state.more()
    expect(new URL(requests[2]!.url, 'https://example.test').searchParams.get('after')).toBe('1')
    await respond(2, page(2))
    expect(state.rows.value.map(row => row.id)).toEqual([1, 2])
  })

  it.each(['query', 'filter'])('returns to unfiltered browsing after clearing the last %s', async kind => {
    const filters = defaults()
    if (kind === 'filter') filters.metal = [300, 300]
    const { selection, state } = start({ query: kind === 'query' ? 'license' : '', filters })
    await beginSearch(); await respond(0, page(1, true)); await respond(1, { total: 44 })
    selection.value = { query: '', filters: defaults() }; await beginSearch()
    expect(state.rows.value).toEqual([answer(1)])
    expect(state.pending.value).toBe(true)
    expect(Object.fromEntries(new URL(requests[2]!.url, 'https://example.test').searchParams)).toEqual({ after: '0', q: '', include_empty: '1', track: 'all' })
    await respond(2, page(2, true)); await respond(3, { total: 100 })
    expect(state.rows.value).toEqual([answer(2)])
    expect(state.displayed.value).toEqual({ query: '', filters: defaults() })
    expect(state.total.value).toBe(100)
    expect(state.pending.value).toBe(false)
  })

  it('reports a current failure while ignoring aborted failures from earlier requests', async () => {
    const { selection, state } = start()
    await beginSearch()
    selection.value.query = 'second'; await beginSearch()
    requests[0]!.reject(new DOMException('Aborted', 'AbortError')); await flush()
    expect(state.error.value).toBe('')
    expect(state.busy.value).toBe(true)
    requests[1]!.reject(new Error('Offline')); await flush()
    expect(state.error.value).toBe('Offline')
    expect(state.busy.value).toBe(false)
    expect(state.hasMore.value).toBe(false)
    expect(state.canRetry.value).toBe(true)
    selection.value.query = 'ab'; await nextTick()
    expect(state.canRetry.value).toBe(false)
    state.retry(); expect(requests).toHaveLength(2)
  })

  it('queries and pages cross-criterion projects in the same result lifecycle', async () => {
    const filters = defaults(); filters.conditions = [{ criterion: 'license', status: 'Met' }]
    const { state } = start({ query: '', filters })
    await beginSearch()
    expect(requests[0]!.url).toContain('/api/project-search?')
    const first = { id: 1, name: 'One', evidence: [] }
    await respond(0, { projects: [first], has_more: true, next_after: 1, query_ms: 2 })
    expect(state.projects.value).toEqual([first])
    expect(state.rows.value).toEqual([])
    expect(requests[1]!.url).toContain('/api/project-count?')
    await respond(1, { total: 2 })
    state.more()
    const second = { id: 2, name: 'Two', evidence: [] }
    await respond(2, { projects: [second], has_more: false, next_after: 2, query_ms: 1 })
    expect(state.projects.value).toEqual([first, second])
  })

  it('cancels scheduled work and active requests when its scope is disposed', async () => {
    const first = start(); first.scope.stop()
    await beginSearch(); expect(requests).toHaveLength(0)
    const second = start(); await beginSearch()
    second.scope.stop()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, page(1))
    expect(second.state.rows.value).toEqual([])
  })
})

describe('busy count recovery', () => {
  async function busy(index: number) {
    requests[index]!.resolve({ ok: false, status: 503, json: async () => ({ error: 'Another count is running.', code: 'count_busy' }) })
    await flush()
  }

  it('retries a busy count while keeping its displayed rows', async () => {
    const { state } = start()
    await beginSearch(); await respond(0, page(1)); await busy(1)
    expect(state.countError.value).toBe(false)
    expect(state.rows.value).toEqual([answer(1)])
    await vi.advanceTimersByTimeAsync(999)
    expect(requests).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(1)
    expect(requests[2]!.url).toBe(requests[1]!.url)
    await respond(2, { total: 12, projects_total: 8 })
    expect(state.total.value).toBe(12)
    expect(state.projectsTotal.value).toBe(8)
  })

  it('cancels a scheduled retry when filters change or the explorer is disposed', async () => {
    const { selection, scope } = start()
    await beginSearch(); await respond(0, page(1)); await busy(1)
    selection.value.query = 'changed'
    await beginSearch()
    await respond(2, page(2)); await busy(3)
    scope.stop()
    await vi.advanceTimersByTimeAsync(2000)
    expect(requests).toHaveLength(4)
  })

  it('bounds retries and lets the user retry after continued contention', async () => {
    const { state } = start()
    await beginSearch(); await respond(0, page(1))
    for (let attempt = 0; attempt <= 10; attempt++) {
      await busy(attempt + 1)
      await vi.advanceTimersByTimeAsync(1000)
    }
    expect(requests).toHaveLength(12)
    expect(state.countError.value).toBe(true)
    state.retryCount()
    await respond(12, { total: 1 })
    expect(state.total.value).toBe(1)
    expect(state.countError.value).toBe(false)
  })
})
