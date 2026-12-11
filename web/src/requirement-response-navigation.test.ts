import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import App from './App.vue'
import FilterPanel from './components/FilterPanel.vue'
import { readSharedSearch } from './search-sharing'
import type { FindingsResult, HurdleLevel } from './findings-types'

let app: ReturnType<typeof mount> | undefined
const generation = 'a'.repeat(64)
const examples = [
  { study: 'requirements', level: 'silver', criterion: 'access_continuity', id: 'access_continuity', count: 112, total: 153, criteria: 55, score: 198 },
  { study: 'baseline-requirements', level: 'baseline-3', criterion: 'osps_qa_07_01', id: 'OSPS-QA-07.01', count: 75, total: 77, criteria: 21, score: 295 },
] as const

function cohort(params: URLSearchParams, example: typeof examples[number]): FindingsResult {
  return {
    snapshot: { sha256: 'snapshot', generation, acquired_at: '2026-12-08T00:00:00Z', projects: 15137, catalog_revision: 'catalog' },
    cohort: { level: params.get('level') as HurdleLevel, mode: 'remaining', value: Number(params.get('value')), denominator: example.total,
      candidates: example.total, prerequisite_excluded: 0, score_mismatch_excluded: 0, criteria_count: example.criteria },
    ranking: [{ criterion: example.criterion, description: 'The project MUST meet this criterion.', projects: example.count, sole_remaining: example.count,
      percent_of_cohort: example.count / example.total * 100, reasons: { unmet_required: example.count } }],
  }
}
function render() { app = mount(App, { attachTo: document.body, global: { stubs: { ElDialog: true } } }); return app }
async function settle() { await flushPromises(); await vi.advanceTimersByTimeAsync(200); await flushPromises() }

beforeEach(() => { vi.useFakeTimers(); window.history.replaceState(null, '', '/') })
afterEach(() => {
  app?.unmount(); app = undefined
  vi.useRealTimers(); vi.unstubAllGlobals()
  document.body.innerHTML = ''; window.history.replaceState(null, '', '/')
})

describe('Last Hurdle focused response links', () => {
  it.each(examples)('opens and restores the $study focused criterion with its points condition', async example => {
    const fetch = vi.fn(async (address: string) => {
      const url = new URL(address, 'https://example.test')
      let data: unknown = { rows: [], has_more: false, next_after: 0, query_ms: 0 }
      if (url.pathname === '/api/findings' || url.pathname === '/api/baseline-findings') data = cohort(url.searchParams, example)
      if (url.pathname === '/api/count') data = { total: example.count, projects_total: example.count }
      if (url.pathname === '/api/dataset') data = { checked_at: '2026-12-08T00:00:00Z' }
      return { ok: true, json: async () => data }
    })
    vi.stubGlobal('fetch', fetch)
    window.history.replaceState(null, '', `/#findings/${example.study}`)
    const wrapper = render()
    await settle()
    const link = wrapper.get('[data-testid="continuity-responses"]')
    expect(link.text()).toBe('Explore responses →')
    const href = link.attributes('href')!
    const expected = {
      criteria: [{ id: example.id }], advanced: { received_points: 'no' }, includeEmpty: true, statuses: [], responseGroup: null,
      ...(example.study === 'requirements'
        ? { metalLevel: ['silver'], baselineLevel: 'none', metal: [198, 198] }
        : { metalLevel: 'none', baselineLevel: ['baseline-3'], baseline: [295, 295] }),
    }
    expect(readSharedSearch(href)?.filters).toMatchObject(expected)
    expect(new URLSearchParams(href.slice('#responses?'.length)).get('criterion')).toBe(example.id)
    await link.trigger('click')
    await settle()
    expect(wrapper.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(wrapper.getComponent(FilterPanel).props('filters')).toMatchObject(expected)
    expect(readSharedSearch(window.location.hash)?.filters).toMatchObject(expected)
    expect(wrapper.get('[data-testid="results-heading"]').text()).toContain(String(example.count))
    for (const path of ['/api/search?', '/api/count?']) {
      const address = fetch.mock.calls.filter(([url]) => url.startsWith(path)).at(-1)![0]
      const params = new URL(address, 'https://example.test').searchParams
      expect(params.get('received_points')).toBe('0')
      expect(params.get('criterion')).toBe(example.id)
      expect(params.get(example.study === 'requirements' ? 'gteq' : 'baseline_gteq')).toBe(String(example.score))
      expect(params.get(example.study === 'requirements' ? 'lteq' : 'baseline_lteq')).toBe(String(example.score))
    }
    await wrapper.get('[data-testid="view-findings"]').trigger('click')
    expect(window.location.hash).toBe(`#findings/${example.study}`)
    wrapper.unmount(); app = undefined
    window.history.replaceState(null, '', href)
    const restored = render()
    await settle()
    expect(restored.get('[data-testid="panel-responses"]').isVisible()).toBe(true)
    expect(restored.getComponent(FilterPanel).props('filters')).toMatchObject(expected)
    await restored.get('[data-testid="filter-status-tab"]').trigger('click')
    expect(restored.get('[data-testid="filter-received-points"] [data-value="no"]').attributes('aria-pressed')).toBe('true')
  })
})
