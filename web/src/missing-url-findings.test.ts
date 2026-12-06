import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import MissingUrlFindings from './components/MissingUrlFindings.vue'
import { missingUrlCsv, useMissingUrlFindings, type MissingUrlResult } from './missing-url-findings'

function result(): MissingUrlResult {
  return {
    snapshot: { sha256: 'hidden-snapshot-hash', generation: 'one', acquisition_started_at: '2026-12-01T04:02:11Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T20:30:00Z' },
    levels: [
      { level: 'passing', eligible_assessments: 9298, score_mismatch_excluded: 1, verified_assessments: 9297, matching_assessments: 547, matching_responses: 770, justification_qualified_responses: 671, justification_qualified_assessments: 458, assessments_with_only_qualified_url_conditions: 19, only_url_responses: 58, only_url_condition_count_distribution: { 1: 8, 2: 4, 3: 1, 4: 1, 5: 1, 6: 1, 8: 3 } },
      { level: 'silver', eligible_assessments: 4838, score_mismatch_excluded: 0, verified_assessments: 4838, matching_assessments: 104, matching_responses: 181, justification_qualified_responses: 181, justification_qualified_assessments: 104, assessments_with_only_qualified_url_conditions: 8, only_url_responses: 29, only_url_condition_count_distribution: { 1: 4, 3: 1, 4: 2, 14: 1 } },
      { level: 'gold', eligible_assessments: 405, score_mismatch_excluded: 0, verified_assessments: 405, matching_assessments: 235, matching_responses: 447, justification_qualified_responses: 447, justification_qualified_assessments: 235, assessments_with_only_qualified_url_conditions: 0, only_url_responses: 0, only_url_condition_count_distribution: {} },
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

describe('missing URL findings', () => {
  it('shows only aggregate qualified counts, per-level comparisons, completion counts and dates', async () => {
    const fetch = vi.fn().mockResolvedValue(response(result())); vi.stubGlobal('fetch', fetch)
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toBe('Reading the URL analysis…')
    await flushPromises()
    expect(fetch.mock.calls[0]![0]).toBe('/api/missing-url-findings')
    expect(wrapper.get('[data-testid="url-summary"]').text()).toContain('797 assessments have 1,299 responses')
    expect(wrapper.get('[data-testid="url-summary"]').text()).toContain('27 assessments')
    expect(wrapper.findAll('[data-testid="url-level-row"]')).toHaveLength(result().levels.length)
    expect(wrapper.get('[data-testid="url-level-row"]').text()).toContain('9,297')
    expect(wrapper.get('[data-testid="url-distribution-row"]').text()).toBe('112')
    expect(wrapper.get('[data-testid="url-criterion-row"]').text()).toContain('316')
    const chart = wrapper.get('[data-testid="missing-url-chart"]')
    expect(chart.text()).toContain('0% — 100%')
    expect(chart.text()).toContain('58.0%')
    expect(chart.text()).toContain('235 / 405')
    const widths = chart.findAll('[data-testid="chart-bar"]').map(bar => Number.parseFloat((bar.element as HTMLElement).style.width))
    expect(widths[0]).toBeCloseTo(458 / 9297 * 100, 4)
    expect(widths[1]).toBeCloseTo(104 / 4838 * 100, 4)
    expect(widths[2]).toBeCloseTo(235 / 405 * 100, 4)
    expect(wrapper.text()).not.toContain('hidden-snapshot-hash')
    expect(wrapper.findAll('a')).toHaveLength(0)
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 20:30 UTC')
  })

  it('filters badge populations locally and ranks only-remaining conditions with a Gold empty state', async () => {
    const fetch = vi.fn().mockResolvedValue(response(result())); vi.stubGlobal('fetch', fetch)
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('silver')
    expect(wrapper.findAll('[data-testid="url-level-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="url-summary"]').text()).toContain('104 assessments have 181 responses')
    expect(wrapper.findAll('[data-testid="missing-url-chart"] [data-testid="chart-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="missing-url-chart"]').text()).toContain('104 / 4,838')
    expect(wrapper.get('[data-testid="missing-url-chart"]').text()).not.toContain('235 / 405')
    expect(wrapper.findAll('[data-testid="url-criterion-row"]')).toHaveLength(result().rankings.filter(row => row.level === 'silver').length)
    await wrapper.getComponent('[data-testid="url-only-toggle"]').setValue(true)
    expect(wrapper.get('[data-testid="url-criterion-count"]').text()).toBe('7')
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('gold')
    expect(wrapper.get('[data-testid="url-summary"]').text()).toContain('235 assessments have 447 responses')
    expect(wrapper.get('[data-testid="url-completion"]').text()).toContain('No assessments at this level')
    expect(wrapper.get('[data-testid="url-empty"]').text()).toBe('No criteria match this selection.')
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('all')
    expect(wrapper.findAll('[data-testid="url-criterion-row"]')).toHaveLength(result().rankings.filter(row => row.only_url_assessments > 0).length)
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('shows an undefined rate instead of zero percent when no assessments were examined', async () => {
    const data = result()
    data.levels = [{ ...data.levels[0]!, verified_assessments: 0, justification_qualified_assessments: 0, only_url_condition_count_distribution: {} }]
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(data)))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="missing-url-chart"] [data-testid="chart-value"]').text()).toContain('—')
    expect(wrapper.get('[data-testid="missing-url-chart"] [data-testid="chart-bar"]').attributes('style')).toContain('width: 0%')
  })

  it('opens full criterion wording and guidance for the row’s badge without requesting project responses', async () => {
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
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('retries loading failures and downloads the visible aggregate ranking', async () => {
    const fetch = vi.fn().mockRejectedValueOnce(new Error('Analysis unavailable')).mockResolvedValue(response(result()))
    vi.stubGlobal('fetch', fetch)
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Analysis unavailable')
    await wrapper.get('[data-testid="url-retry"]').trigger('click'); await flushPromises()
    await wrapper.getComponent('[data-testid="url-level-select"]').setValue('silver')
    await wrapper.getComponent('[data-testid="url-only-toggle"]').setValue(true)
    const create = vi.fn(() => 'blob:aggregate'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('missing-urls-silver-only-remaining.csv')
    })
    await wrapper.get('[data-testid="url-export"]').trigger('click')
    expect(click).toHaveBeenCalledOnce(); expect(create).toHaveBeenCalledOnce(); expect(revoke).toHaveBeenCalledWith('blob:aggregate')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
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
    let state!: ReturnType<typeof useMissingUrlFindings>
    const wrapper = mount(defineComponent({ setup() { state = useMissingUrlFindings(); return () => h('div') } }))
    wrapper.unmount()
    expect(signal.aborted).toBe(true)
    if (outcome === 'resolve') resolve(response(result()))
    else reject(new Error('Aborted'))
    await flushPromises()
    expect(state.result.value).toBeNull(); expect(state.error.value).toBe('')
  })
})
