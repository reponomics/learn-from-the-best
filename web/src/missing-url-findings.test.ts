import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { readSharedSearch } from './search-sharing'
import MissingUrlFindings from './components/MissingUrlFindings.vue'
import FindingSelect from './components/FindingSelect.vue'
import { missingUrlCsv, useMissingUrlFindings, type MissingUrlResult } from './missing-url-findings'

function result(): MissingUrlResult {
  return {
    snapshot: { sha256: 'hidden-snapshot-hash', generation: 'hidden-generation-value', acquisition_started_at: '2026-12-01T04:02:11Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T20:30:00Z' },
    levels: [
      { level: 'passing', eligible_assessments: 9298, score_mismatch_excluded: 1, verified_assessments: 9297, matching_assessments: 547, matching_responses: 770, justification_qualified_responses: 671, justification_qualified_assessments: 458, assessments_with_only_qualified_url_conditions: 19, only_url_responses: 58, only_url_condition_count_distribution: { 1: 8, 2: 4, 3: 1, 4: 1, 5: 1, 6: 1, 8: 3 } },
      { level: 'silver', eligible_assessments: 4838, score_mismatch_excluded: 0, verified_assessments: 4838, matching_assessments: 104, matching_responses: 181, justification_qualified_responses: 181, justification_qualified_assessments: 104, assessments_with_only_qualified_url_conditions: 8, only_url_responses: 29, only_url_condition_count_distribution: { 1: 4, 3: 1, 4: 2, 14: 1 } },
      { level: 'gold', eligible_assessments: 405, score_mismatch_excluded: 0, verified_assessments: 405, matching_assessments: 235, matching_responses: 447, justification_qualified_responses: 447, justification_qualified_assessments: 235, assessments_with_only_qualified_url_conditions: 0, only_url_responses: 0, only_url_condition_count_distribution: {} },
    ],
    missing_link_rankings: [
      { level: 'passing', criterion: 'report_process', assessments: 400 },
      { level: 'silver', criterion: 'external_dependencies', assessments: 200 },
      { level: 'silver', criterion: 'bus_factor', assessments: 20 },
      { level: 'gold', criterion: 'test_invocation', assessments: 300 },
    ],
    rankings: [
      { level: 'passing', criterion: 'report_process', assessments: 320, justification_qualified: 316, only_url_assessments: 12 },
      { level: 'silver', criterion: 'external_dependencies', assessments: 74, justification_qualified: 74, only_url_assessments: 7 },
      { level: 'silver', criterion: 'bus_factor', assessments: 5, justification_qualified: 5, only_url_assessments: 3 },
      { level: 'gold', criterion: 'test_invocation', assessments: 168, justification_qualified: 168, only_url_assessments: 0 },
    ],
  }
}
const response = (data: unknown) => ({ ok: true, json: async () => data })
const wrappers: VueWrapper[] = []
function start() { const wrapper = mount(MissingUrlFindings); wrappers.push(wrapper); return wrapper }
afterEach(() => { wrappers.splice(0).forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('missing URL finding', () => {
  it('gives each row a criterion-specific search with a clear scope and consistent click behavior', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(result())))
    const wrapper = start(); await flushPromises()
    const rows = wrapper.findAll('[data-testid="url-criterion-row"]')
    expect(rows).toHaveLength(1)
    for (const row of rows) {
      const link = row.get('[data-testid="url-responses"]')
      expect(link.text()).toBe('Explore responses →')
      expect(link.attributes('aria-describedby')).toBe('url-response-scope')
      expect(readSharedSearch(link.attributes('href')!)?.filters).toMatchObject({
        criteria: [{ id: row.attributes('data-criterion') }], statuses: ['Met'], baselineLevel: 'none',
        advanced: { met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
      })
    }
    const passing = rows[0]!.get('[data-testid="url-responses"]')
    expect(readSharedSearch(passing.attributes('href')!)?.filters).toMatchObject({ metalLevel: ['passing'], metal: [0, 99] })
    expect(wrapper.get('[data-testid="url-response-scope"]').text()).toContain('justification of at least five characters and no URL')
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('silver')
    const link = wrapper.get('[data-testid="url-responses"]')
    const selection = readSharedSearch(link.attributes('href')!)!
    expect(selection.filters.criteria).toEqual([{ id: 'external_dependencies' }])
    expect(selection.filters.metal).toEqual([100, 199])
    for (const modifier of ['ctrlKey', 'metaKey', 'shiftKey', 'altKey']) {
      const click = new MouseEvent('click', { bubbles: true, cancelable: true, [modifier]: true })
      link.element.dispatchEvent(click)
      expect(click.defaultPrevented).toBe(false)
    }
    expect(wrapper.emitted('responses')).toBeUndefined()
    await link.trigger('click')
    expect(wrapper.emitted('responses')).toEqual([[selection]])
  })

  it('leads with the completion subset and a per-assessment badge figure', async () => {
    const fetch = vi.fn().mockResolvedValue(response(result())); vi.stubGlobal('fetch', fetch)
    const wrapper = start()
    expect(wrapper.find('[data-testid="missing-url-story"]').exists()).toBe(true)
    expect(wrapper.get('h2').text()).toBe('Missing links')
    expect(wrapper.get('[role="status"]').text()).toBe('Reading the URL finding…')
    await flushPromises()
    expect(fetch.mock.calls[0]![0]).toBe('/api/missing-url-findings')
    expect(fetch).toHaveBeenCalledOnce()
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b27\b/)
    expect(wrapper.get('[data-testid="url-single"]').text()).toMatch(/\b12\b/)
    const checks = wrapper.get('[data-testid="url-checks"]')
    for (const label of ['Met', 'Justification', 'Required URL', '100%', 'Complete score']) expect(checks.text()).toContain(label)
    expect(checks.find('[aria-label="URL missing"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-testid="url-badge-row"]')).toHaveLength(3)
    for (const [level, label, count] of [['passing', 'Passing', 19], ['silver', 'Silver', 8], ['gold', 'Gold', 0]] as const) {
      const row = wrapper.get(`[data-testid="url-badge-row"][data-level="${level}"]`)
      expect(row.text()).toContain(label)
      expect(row.get('strong').text()).toBe(String(count))
      expect(row.findAll('[data-testid="url-assessment-dot"]')).toHaveLength(count)
      expect(row.find('[data-testid="url-badge-bar"]').exists()).toBe(false)
    }
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 20:30 UTC')
    expect(wrapper.text()).not.toContain('hidden-snapshot-hash')
    expect(wrapper.text()).not.toContain('hidden-generation-value')
    expect(wrapper.get('[data-testid="url-responses"]').attributes('href')).toMatch(/^#responses\?search=1&/)
    for (const selector of ['url-export', 'url-only-toggle', 'missing-url-chart', 'url-distribution', 'url-levels']) {
      expect(wrapper.find(`[data-testid="${selector}"]`).exists()).toBe(false)
    }
  })

  it('defaults to Passing, offers only badge levels, and keeps completion figures fixed', async () => {
    const fetch = vi.fn().mockResolvedValue(response(result())); vi.stubGlobal('fetch', fetch)
    const wrapper = start(); await flushPromises()
    expect(wrapper.getComponent(FindingSelect).props()).toMatchObject({
      modelValue: 'passing', options: [{ value: 'passing' }, { value: 'silver' }, { value: 'gold' }],
    })
    expect(wrapper.get('[data-testid="url-ranking-caption"]').text()).toContain('In-progress assessments targeting Passing')
    expect(wrapper.findAll('[data-testid="url-criterion-count"]').map(cell => cell.text())).toEqual(['400'])
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('silver')
    expect(wrapper.findAll('[data-testid="url-criterion-count"]').map(cell => cell.text())).toEqual(['200', '20'])
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b27\b/)
    expect(wrapper.get('[data-testid="url-single"]').text()).toMatch(/\b12\b/)
    expect(wrapper.findAll('[data-testid="url-badge-row"]')).toHaveLength(3)
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('gold')
    expect(wrapper.find('[data-testid="url-empty"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid="url-criterion-count"]').map(cell => cell.text())).toEqual(['300'])
    expect(readSharedSearch(wrapper.get('[data-testid="url-responses"]').attributes('href')!)?.filters.metal).toEqual([200, 299])
    expect(wrapper.get('[data-testid="url-ranking-caption"]').text()).toContain('In-progress assessments targeting Gold')
    expect(wrapper.find('[data-testid="url-responses"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b27\b/)
    expect(wrapper.get('[data-testid="url-single"]').text()).toMatch(/\b12\b/)
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('derives both headline counts and the badge figure from the loaded publication', async () => {
    const data = result()
    Object.assign(data.levels[0]!, { assessments_with_only_qualified_url_conditions: 4, only_url_responses: 5, only_url_condition_count_distribution: { 1: 3, 2: 1 } })
    Object.assign(data.levels[1]!, { assessments_with_only_qualified_url_conditions: 2, only_url_responses: 4, only_url_condition_count_distribution: { 1: 1, 3: 1 } })
    data.rankings[0]!.only_url_assessments = 4
    data.rankings[1]!.only_url_assessments = 2
    data.rankings[2]!.only_url_assessments = 1
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b6\b/)
    expect(wrapper.get('[data-testid="url-single"]').text()).toMatch(/\b4\b/)
    expect(wrapper.findAll('[data-testid="url-assessment-dot"]')).toHaveLength(6)
    expect(wrapper.findAll('[data-testid="url-assessment-dot"].single')).toHaveLength(4)
    expect(wrapper.get('[data-testid="url-summary"]').text()).not.toMatch(/\b27\b/)
    expect(wrapper.get('[data-testid="url-single"]').text()).not.toMatch(/\b12\b/)
  })

  it('uses a bar for a large badge group without creating an unbounded dot grid', async () => {
    const data = result()
    Object.assign(data.levels[0]!, { assessments_with_only_qualified_url_conditions: 101, only_url_responses: 165, only_url_condition_count_distribution: { 1: 37, 2: 64 } })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    const passing = wrapper.get('[data-testid="url-badge-row"][data-level="passing"]')
    expect(passing.get('strong').text()).toBe('101')
    expect(passing.findAll('[data-testid="url-assessment-dot"]')).toHaveLength(0)
    expect(passing.find('[data-testid="url-badge-bar"]').exists()).toBe(true)
    expect(Number.parseFloat((passing.get('[data-testid="url-badge-bar"]').element as HTMLElement).style.width)).toBeCloseTo(37 / 101 * 100, 4)
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b109\b/)
  })

  it('still shows missing-link criteria when no assessments have only URLs left', async () => {
    const data = result()
    for (const row of data.levels) Object.assign(row, { assessments_with_only_qualified_url_conditions: 0, only_url_responses: 0, only_url_condition_count_distribution: {} })
    for (const row of data.rankings) row.only_url_assessments = 0
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b0\b/)
    expect(wrapper.find('[data-testid="url-empty"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid="url-assessment-dot"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-testid="url-criterion-row"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="url-responses"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="url-response-scope"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('NaN')
    expect(wrapper.text()).not.toContain('Infinity')
  })

  it('limits the criterion comparison to five rows within the selected badge level', async () => {
    const data = result()
    data.missing_link_rankings!.push(...Array.from({ length: 7 }, (_, index) => ({ level: 'passing' as const, criterion: `extra_${index}`, assessments: 100 - index })))
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('passing')
    expect(wrapper.findAll('[data-testid="url-criterion-row"]')).toHaveLength(5)
    expect(wrapper.findAll('[data-testid="url-criterion-count"]').map(cell => cell.text())).toEqual(['400', '100', '99', '98', '97'])
    expect(wrapper.find('[data-criterion="bus_factor"]').exists()).toBe(false)
  })

  it.each(['empty', 'legacy'])('distinguishes %s rankings without substituting the completion subset', async state => {
    const data = result()
    if (state === 'legacy') delete data.missing_link_rankings
    else data.missing_link_rankings = []
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    expect(wrapper.findAll('[data-testid="url-criterion-row"]')).toHaveLength(0)
    expect(wrapper.find('[data-testid="url-responses"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="url-response-scope"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="url-empty"]').exists()).toBe(state === 'empty')
    expect(wrapper.find('[data-testid="url-ranking-unavailable"]').exists()).toBe(state === 'legacy')
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b27\b/)
  })

  it('opens the selected criterion’s wording without requesting individual responses', async () => {
    const fetch = vi.fn(async (address: string) => address.startsWith('/api/criterion') ? response({ variants: [
      { level: 'silver', description: 'Silver bus factor requirement.', details: 'Full Silver guidance, including its URL requirement.' },
      { level: 'gold', description: 'Gold bus factor requirement.' },
    ] }) : response(result()))
    vi.stubGlobal('fetch', fetch)
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('silver')
    const row = wrapper.get('[data-testid="url-criterion-row"][data-criterion="bus_factor"]')
    expect(fetch).toHaveBeenCalledOnce()
    await row.get('[data-testid="disclosure-toggle"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toBe('/api/criterion?id=bus_factor')
    expect(row.text()).toContain('Silver bus factor requirement.')
    expect(row.text()).toContain('Full Silver guidance, including its URL requirement.')
    expect(row.text()).not.toContain('Gold bus factor requirement.')
    expect((row.get('[data-testid="criterion-details"]').element as HTMLDetailsElement).open).toBe(true)
    await row.get('[data-testid="disclosure-toggle"]').trigger('click')
    expect((row.get('[data-testid="criterion-details"]').element as HTMLDetailsElement).open).toBe(false)
    expect(fetch.mock.calls.map(call => call[0])).toEqual(['/api/missing-url-findings', '/api/criterion?id=bus_factor'])
  })

  it('recovers from a failed publication request', async () => {
    const fetch = vi.fn().mockRejectedValueOnce(new Error('Analysis unavailable')).mockResolvedValue(response(result()))
    vi.stubGlobal('fetch', fetch)
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Analysis unavailable')
    expect(wrapper.find('[data-testid="url-summary"]').exists()).toBe(false)
    await wrapper.get('[data-testid="url-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="url-summary"]').text()).toMatch(/\b27\b/)
    expect(fetch).toHaveBeenCalledTimes(2)
  })
})

function startState() {
  let state!: ReturnType<typeof useMissingUrlFindings>
  const wrapper = mount(defineComponent({ setup() { state = useMissingUrlFindings(); return () => h('div') } }))
  wrappers.push(wrapper)
  return { state, wrapper }
}

describe('missing URL aggregate helpers', () => {
  it('keeps both count definitions and badge-filtered distributions available to callers', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(result())))
    const { state } = startState()
    expect(state.rows.value).toEqual([])
    expect(state.levels.value).toEqual([])
    expect(state.distribution.value).toEqual([])
    expect(state.totals.value).toEqual({ assessments: 0, responses: 0, only: 0 })
    await flushPromises()
    expect(state.totals.value).toEqual({ assessments: 797, responses: 1299, only: 27 })
    expect(state.rows.value.map(row => state.count(row))).toEqual([316, 168, 74, 5])
    expect(state.distribution.value[0]).toEqual({ urls: 1, assessments: 12 })
    expect(state.distribution.value.at(-1)).toEqual({ urls: 14, assessments: 1 })
    state.only.value = true
    expect(state.rows.value.map(row => state.count(row))).toEqual([12, 7, 3])
    state.level.value = 'silver'
    expect(state.levels.value.map(row => row.level)).toEqual(['silver'])
    expect(state.totals.value).toEqual({ assessments: 104, responses: 181, only: 8 })
    expect(state.distribution.value).toEqual([{ urls: 1, assessments: 4 }, { urls: 3, assessments: 1 }, { urls: 4, assessments: 2 }, { urls: 14, assessments: 1 }])
    state.level.value = 'gold'
    expect(state.rows.value).toEqual([])
    expect(state.distribution.value).toEqual([])
  })

  it('orders tied criterion counts consistently across badge groups', async () => {
    const data = result()
    data.rankings = [
      { level: 'passing', criterion: 'b', assessments: 4, justification_qualified: 4, only_url_assessments: 4 },
      { level: 'silver', criterion: 'a', assessments: 4, justification_qualified: 4, only_url_assessments: 4 },
      { level: 'passing', criterion: 'a', assessments: 4, justification_qualified: 4, only_url_assessments: 4 },
    ]
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const { state } = startState(); await flushPromises()
    expect(state.rows.value.map(row => `${row.criterion}:${row.level}`)).toEqual(['a:passing', 'a:silver', 'b:passing'])
  })

  it('exports only aggregate columns and selected count definitions, with spreadsheet-safe labels', () => {
    const rows = result().rankings
    expect(missingUrlCsv(rows, false)).toContain('"passing","report_process","316","all_qualified_url_omissions"')
    expect(missingUrlCsv(rows, true)).toContain('"silver","bus_factor","3","only_url_conditions_remaining"')
    rows[0]!.criterion = '=FORMULA("x")'
    expect(missingUrlCsv(rows, false)).toContain('"\'=FORMULA(""x"")"')
    expect(missingUrlCsv([], true)).toBe('"level","criterion","assessments","scope"\r\n')
  })

  it.each(['resolve', 'reject'])('ignores a request that %ss after the view is unmounted', async outcome => {
    let resolve!: (value: unknown) => void, reject!: (reason: Error) => void
    let signal!: AbortSignal
    vi.stubGlobal('fetch', vi.fn((_url: string, options: { signal: AbortSignal }) => {
      signal = options.signal
      return new Promise((yes, no) => { resolve = yes; reject = no })
    }))
    const { state, wrapper } = startState()
    wrapper.unmount()
    expect(signal.aborted).toBe(true)
    if (outcome === 'resolve') resolve(response(result()))
    else reject(new Error('Aborted'))
    await flushPromises()
    expect(state.result.value).toBeNull(); expect(state.error.value).toBe('')
  })
})
