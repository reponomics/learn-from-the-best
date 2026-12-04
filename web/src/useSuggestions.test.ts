import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref, type EffectScope } from 'vue'
import { useSuggestions } from './useSuggestions'
import type { SearchTarget } from './types'

interface PendingRequest { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
let requests: PendingRequest[]
let scopes: EffectScope[]
const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); await nextTick() }
function start(initialTerm = '', initialTarget: SearchTarget = 'projects') {
  const term = ref(initialTerm), target = ref(initialTarget), scope = effectScope()
  scopes.push(scope)
  const state = scope.run(() => useSuggestions(term, target))!
  return { term, target, scope, state }
}
async function lookup() { await nextTick(); await vi.advanceTimersByTimeAsync(150) }
async function respond(index: number, data: unknown) { requests[index]!.resolve({ ok: true, json: async () => data }); await flush() }

beforeEach(() => {
  vi.useFakeTimers(); requests = []; scopes = []
  vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => requests.push({ url, signal: options.signal, resolve, reject }))))
})
afterEach(() => { scopes.forEach(scope => scope.stop()); vi.useRealTimers(); vi.unstubAllGlobals() })

describe('shared-field suggestions', () => {
  it('does not look up response text, and waits for a useful project term', async () => {
    const { term, target } = start('review', 'responses')
    await lookup(); expect(requests).toHaveLength(0)
    target.value = 'projects'; term.value = 'a'; await lookup(); expect(requests).toHaveLength(0)
    term.value = '  '; await lookup(); expect(requests).toHaveLength(0)
    term.value = 'vlc'; await lookup(); expect(requests).toHaveLength(1)
    expect(requests[0]!.url).toBe('/api/projects?q=vlc')
  })

  it('debounces and maps project options, including incomplete records', async () => {
    const { term, state } = start('vl')
    await vi.advanceTimersByTimeAsync(100)
    term.value = 'vlc'; await nextTick(); await vi.advanceTimersByTimeAsync(149)
    expect(requests).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(state.busy.value).toBe(true)
    await respond(0, { projects: [{ id: 234, name: 'VLC', repo_url: 'https://example.test/vlc' }, { id: 7, name: null }] })
    expect(state.options.value).toEqual([
      { id: 234, label: 'VLC', description: 'https://example.test/vlc', project: { id: 234, name: 'VLC', repo_url: 'https://example.test/vlc' } },
      { id: 7, label: 'Project 7', description: '', project: { id: 7, name: null } },
    ])
    expect(state.busy.value).toBe(false)
  })

  it('loads criterion suggestions for filter selection', async () => {
    const { term, state } = start('', 'criteria')
    await lookup(); expect(requests).toHaveLength(0)
    term.value = 'osps_ac_01_01'; await lookup()
    expect(requests[0]!.url).toBe('/api/criteria?q=osps_ac_01_01')
    const criterion = { id: 'OSPS-AC-01.01', description: 'Access controls' }
    await respond(0, { criteria: [criterion] })
    expect(state.options.value).toEqual([{ id: criterion.id, label: criterion.id, description: criterion.description, criterion }])
  })

  it('offers languages without requiring a typed term and includes counts', async () => {
    const { state } = start('', 'languages')
    await lookup()
    expect(requests[0]!.url).toBe('/api/languages?q=')
    const language = { id: 'c', label: 'C', count: 1222 }
    await respond(0, { languages: [language, { id: '@unknown', label: 'Unknown language' }] })
    expect(state.options.value[0]).toEqual({ id: 'c', label: 'C', description: `${(1222).toLocaleString()} projects`, language })
    expect(state.options.value[1]!.language!.id).toBe('@unknown')
  })

  it('discards stale suggestions and errors when the field changes purpose', async () => {
    const { term, target, state } = start('vlc')
    await lookup()
    term.value = 'license'; target.value = 'criteria'; await lookup()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, { projects: [{ id: 234, name: 'VLC' }] })
    expect(state.options.value).toEqual([]); expect(state.busy.value).toBe(true)
    await respond(1, { criteria: [{ id: 'license' }] })
    expect(state.options.value[0]!.id).toBe('license')
    term.value = 'security'; await lookup()
    term.value = 'documentation'; await lookup()
    requests[2]!.reject(new Error('Old failure')); await flush()
    expect(state.error.value).toBe(''); expect(state.busy.value).toBe(true)
    await respond(3, { criteria: [] })
    expect(state.options.value).toEqual([])
  })

  it('exposes a current lookup error and clears it for the next attempt', async () => {
    const { term, state } = start('vlc')
    await lookup()
    requests[0]!.reject(new Error('Lookup unavailable')); await flush()
    expect(state.error.value).toBe('Lookup unavailable'); expect(state.busy.value).toBe(false)
    term.value = 'caffeine'; await lookup()
    expect(state.error.value).toBe('')
    await respond(1, { projects: [] })
    expect(state.options.value).toEqual([])
  })

  it('marks only the current successful lookup completed and resets before the next lookup', async () => {
    const { term, target, state } = start('old')
    expect(state.completed.value).toBe(false)
    await lookup()
    term.value = 'current'; await lookup()
    await respond(0, { projects: [] })
    expect(state.completed.value).toBe(false)
    await respond(1, { projects: [] })
    expect(state.completed.value).toBe(true)
    term.value = 'next'; await nextTick()
    expect(state.completed.value).toBe(false)
    expect(state.busy.value).toBe(false)
    await lookup()
    requests[2]!.reject(new Error('Unavailable')); await flush()
    expect(state.completed.value).toBe(false)
    target.value = 'responses'; await lookup()
    expect(state.completed.value).toBe(false)
  })

  it('cancels queued and active lookup work on disposal', async () => {
    const queued = start('vlc'); queued.scope.stop()
    await lookup(); expect(requests).toHaveLength(0)
    const active = start('vlc'); await lookup(); active.scope.stop()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, { projects: [{ id: 234, name: 'VLC' }] })
    expect(active.state.options.value).toEqual([])
  })
})

it('narrows criterion suggestions by categories and discards stale suggestions after a category change', async () => {
  const term = ref('security'), target = ref<SearchTarget>('criteria'), categories = ref(['Access Control'])
  const scope = effectScope(); scopes.push(scope)
  const state = scope.run(() => useSuggestions(term, target, categories))!
  await lookup()
  expect(new URL(requests[0]!.url, 'http://localhost').searchParams.getAll('category')).toEqual(['Access Control'])
  categories.value.push('Security')
  await lookup()
  expect(requests[0]!.signal?.aborted).toBe(true)
  expect(new URL(requests[1]!.url, 'http://localhost').searchParams.getAll('category')).toEqual(['Access Control', 'Security'])
  await respond(0, { criteria: [{ id: 'old' }] })
  expect(state.options.value).toEqual([])
  await respond(1, { criteria: [{ id: 'current' }] })
  expect(state.options.value[0]?.id).toBe('current')
})
