import { FINDING_TABLE_LIMITS } from './finding-display'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { couplingCsv, couplingParams, researchCsv, useCouplingFindings } from './coupling-findings'
import type { CouplingCriterion, CouplingDetail, CouplingPage, CouplingPair, CouplingResult } from './coupling-findings-types'
import CouplingFindings from './components/CouplingFindings.vue'
import CouplingPlot from './components/CouplingPlot.vue'
import CouplingDetailView from './components/CouplingDetail.vue'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('./finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

const criterion = (id: string): CouplingCriterion => ({ id, label: id.toUpperCase(), description: `Criterion ${id} description.`, track: 'metal', levels: ['passing'], wording: [{ level: 'passing', description: `Criterion ${id} description.` }] })
const pair = (id = 'a:b', phi: number | null = .8): CouplingPair => ({ id, a: id.split(':')[0]!, b: id.split(':')[1]!, n: 200, cells: [90, 10, 10, 90], phi, agreement_percent: 90, minority: 100, conditional: { b_met_given_a_met: 90, b_unmet_given_a_unmet: 90, a_met_given_b_met: 90, a_unmet_given_b_unmet: 90 }, marked: 2 })
function summary(): CouplingResult {
  return { snapshot: { sha256: 'source', generation: 'one', acquired_at: '2026-12-01T04:18:33Z', acquisition_started_at: '2026-12-01T04:00:00Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T10:01:02Z', projects: 14662 }, selection: { population: 'all', track: 'all', scope: 'all', reuse: 'all', min_n: 100, min_state: 20, q: '', sort: 'phi', limit: 200 }, population: { all: 14662, badge: 5364, in_progress: 9298, selected: 14662 }, criteria: [criterion('a'), criterion('b'), criterion('c')], total_pairs: 18145, eligible_pairs: 900, pairs: [pair(), ...Array.from({ length: FINDING_TABLE_LIMITS.coupling }, (_, i) => pair(`c:b${i}`, .7))], limit: 200 }
}
function detail(): CouplingDetail { return { snapshot: summary().snapshot, selection: summary().selection, population: summary().population, pair: { ...pair(), a_definition: criterion('a'), b_definition: criterion('b'), population: 250, excluded: 50, matrix: { statuses: ['Met', 'Unmet', 'N/A', '?'], cells: [[90, 10, 0, 10], [10, 90, 0, 10], [0, 0, 20, 0], [0, 0, 0, 10]] } } } }
function page(id = 1, more = true): CouplingPage { return { snapshot: summary().snapshot, projects: [{ id, name: 'Project example', source_url: `https://www.bestpractices.dev/en/projects/${id}`, repo_url: 'https://example.org/repo', a: { status: 'Met', text: '<script>Literal response</script>' }, b: { status: 'Unmet', text: 'Second response' }, project_entry_attribution: 'Contributor', project_entry_license: 'CC-BY-3.0' }], total: 40, has_more: more, next_after: id } }
const response = (data: unknown) => ({ ok: true, json: async () => data })
let wrappers: VueWrapper[]
beforeEach(() => { wrappers = [] })
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })

it('renders coupling wording with each level’s URL rule and a legacy fallback', () => {
  const data = detail()
  data.pair.a_definition.wording = undefined
  data.pair.a_definition.met_url_required = true
  data.pair.b_definition.levels = ['silver', 'gold']
  data.pair.b_definition.wording = [
    { level: 'silver', description: 'Silver criterion.', met_url_required: false },
    { level: 'gold', description: 'Gold criterion.', met_url_required: true },
  ]
  const wrapper = mount(CouplingDetailView, { props: { detail: data } })
  wrappers.push(wrapper)
  const definitions = wrapper.get('.criterion-definitions').findAll('section')
  expect(definitions[0]!.text()).toContain('Criterion a description. (URL required)')
  expect(definitions[1]!.findAll('p').map(p => p.text())).toContain('Silver criterion.')
  expect(definitions[1]!.findAll('p').map(p => p.text())).toContain('Gold criterion. (URL required)')
})

describe('coupling helpers', () => {
  it('encodes filters and exports complete counts with safe text and numeric negative association', () => {
    const value = summary(); value.pairs = [pair('=SUM("x"):b', -.5)]; value.pairs[0]!.agreement_percent = null
    expect(couplingParams(value.selection).get('min_n')).toBe('100')
    const csv = couplingCsv(value)
    expect(csv).toContain('"\'=SUM(""x"")"'); expect(csv).toContain('"-0.5"'); expect(csv).toContain('"source","one"')
    expect(researchCsv([[null, ' @formula', 'plain']])).toBe('"","\' @formula","plain"\r\n')
    value.snapshot.generation = undefined
    expect(couplingCsv(value)).toContain('"source",""')
  })
})

describe('coupling view', () => {
  let data: CouplingResult, matrix: CouplingDetail, evidence: CouplingPage, fetch: ReturnType<typeof vi.fn>
  function start() { const wrapper = mount(CouplingFindings, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
  beforeEach(() => {
    data = summary(); matrix = detail(); evidence = page()
    fetch = vi.fn(async (url: string) => response(url.startsWith('/api/coupling-finding-projects') ? evidence : url.startsWith('/api/coupling-pair') ? matrix : data))
    vi.stubGlobal('fetch', fetch)
  })
  it('keeps aggregate pair comparisons and matrix counts without requesting assessment evidence', async () => {
    features.FINDING_EVIDENCE_ENABLED = false
    const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="coupling-pair"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="coupling-matrix"]').text()).toContain('90')
    expect(wrapper.get('[data-testid="conditional-bars"]').text()).toContain('A Met → B Met')
    expect(wrapper.find('[data-testid="coupling-matrix"] button').exists()).toBe(false)
    expect(wrapper.find('[data-testid="coupling-evidence"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Project example')
    expect(fetch.mock.calls.map(([url]) => new URL(url, 'https://example.test').pathname)).toEqual(['/api/coupling-findings', '/api/coupling-pair'])
  })
  it('explains support and association, updates every selection, and shows all returned rows', async () => {
    const wrapper = start(); expect(wrapper.text()).toContain('Reading the coupling analysis'); await flushPromises()
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01:02 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:00:00 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:18:33 UTC'); expect(wrapper.text()).toContain('900 eligible criterion pairs')
    expect(wrapper.findAll('[data-testid="coupling-row"]')).toHaveLength(FINDING_TABLE_LIMITS.coupling)
    await wrapper.get('[data-testid="coupling-show-all"]').trigger('click'); expect(wrapper.findAll('[data-testid="coupling-row"]')).toHaveLength(data.pairs.length)
    await wrapper.get('[data-testid="coupling-show-all"]').trigger('click')
    for (const [selector, value, parameter] of [['[data-testid="coupling-population"]', 'badge', 'population=badge'], ['[data-testid="coupling-track"]', 'metal', 'track=metal'], ['[data-testid="coupling-scope"]', 'cross-level', 'scope=cross-level'], ['[data-testid="coupling-reuse"]', 'unmarked', 'reuse=unmarked'], ['[data-testid="coupling-sort"]', 'inverse', 'sort=inverse']] as const) {
      await wrapper.getComponent(selector).setValue(value); await flushPromises(); expect(fetch.mock.calls.at(-1)![0]).toContain(parameter)
    }
    await wrapper.get('[data-testid="coupling-min-n"] input').setValue(200); await wrapper.get('[data-testid="coupling-min-n"] input').trigger('change'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('min_n=200')
    await wrapper.get('[data-testid="coupling-min-state"] input').setValue(30); await wrapper.get('[data-testid="coupling-min-state"] input').trigger('change'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('min_state=30')
    expect(wrapper.get('#coupling-reference-help').text()).toContain('criterion’s ID or alias in square brackets')
    expect(wrapper.text()).toContain('φ (phi) measures how strongly Met and Unmet answers vary together')
  })
  it.each(['typing', 'pasting'])('preserves criterion text while %s and only filters on change', async mode => {
    const wrapper = start()
    await flushPromises()
    fetch.mockClear()
    const input = wrapper.get<HTMLInputElement>('[data-testid="coupling-query"]')
    const query = 'testing or crypto'
    const chunks = mode === 'typing' ? [...query] : [query]
    let expected = ''
    for (const chunk of chunks) {
      expected += chunk
      input.element.value += chunk
      await input.trigger('input')
      await flushPromises()
      expect(input.element.value).toBe(expected)
      expect(fetch).not.toHaveBeenCalled()
    }

    await input.trigger('change')
    await flushPromises()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(new URL(fetch.mock.calls.at(-1)![0], 'https://example.test').searchParams.get('q')).toBe(query)
    expect(input.element.value).toBe(query)

    fetch.mockClear()
    input.element.value = ''
    await input.trigger('input')
    await flushPromises()
    expect(input.element.value).toBe('')
    expect(fetch).not.toHaveBeenCalled()
    await input.trigger('change')
    await flushPromises()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(new URL(fetch.mock.calls.at(-1)![0], 'https://example.test').searchParams.get('q')).toBe('')
  })
  it.each([
    ['Minimum comparable assessments', 'min_n'],
    ['Minimum of each answer state', 'min_state'],
  ])('restores the minimum when %s is cleared and committed', async (label, parameter) => {
    const wrapper = start()
    await flushPromises()
    const input = wrapper.get(`input[aria-label="${label}"]`)
    await input.setValue('')
    await input.trigger('change')
    await flushPromises()

    expect((input.element as HTMLInputElement).value).toBe('1')
    const request = new URL(fetch.mock.calls.at(-1)![0], 'https://example.test')
    expect(request.pathname).toBe('/api/coupling-findings')
    expect(request.searchParams.get(parameter)).toBe('1')
  })
  it('opens a chart point and matrix cell, shows safe original evidence, paginates and restores focus', async () => {
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="coupling-pair"]'); (trigger.element as HTMLElement).focus()
    await trigger.trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('generation=one&after=0&outcome=all')
    expect(wrapper.get('[data-testid="conditional-bars"]').text()).toContain('A Met → B Met')
    expect(wrapper.get('[data-testid="coupling-matrix"]').text()).toContain('50 assessments are excluded')
    expect(wrapper.get('[data-testid="answer-text"]').text()).toBe('<script>Literal response</script>'); expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid="answer-comparison"] a').map(link => link.attributes('href'))).toEqual([
      'https://www.bestpractices.dev/en/projects/1/passing#a',
      'https://www.bestpractices.dev/en/projects/1/passing#b',
    ])
    await wrapper.get('[data-testid="coupling-cell-Met-Unmet"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('a_status=Met&b_status=Unmet')
    await wrapper.get('[data-testid="coupling-clear-cell"]').trigger('click'); await flushPromises()
    await wrapper.getComponent('[data-testid="coupling-evidence-filter"]').setValue('disagree'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=disagree')
    fetch.mockRejectedValueOnce(new Error('Evidence interrupted'))
    await wrapper.get('[data-testid="coupling-evidence-more"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="coupling-evidence"] [role="alert"]').text()).toContain('Evidence interrupted')
    evidence = page(2, false); evidence.projects[0]!.name = null; evidence.projects[0]!.repo_url = 'javascript:alert(1)'; evidence.projects[0]!.a = { status: '?', text: null }
    await wrapper.get('[data-testid="coupling-evidence-retry"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('after=1')
    expect(wrapper.findAll('[data-testid="coupling-evidence-entry"]')).toHaveLength(2); expect(wrapper.text()).toContain('Project 2'); expect(wrapper.text()).toContain('No explanation recorded.')
    await wrapper.get('[data-testid="close-coupling"]').trigger('click'); expect(document.activeElement).toBe(trigger.element)
    await wrapper.get('[data-testid="coupling-plot-point"]').trigger('click'); await flushPromises(); expect(wrapper.find('[data-testid="research-detail"]').exists()).toBe(true)
  })
  it('retries summary/detail/export failures, pins the full export, and handles an empty ranking', async () => {
    fetch.mockRejectedValueOnce(new Error('Summary unavailable'))
    const wrapper = start(); await flushPromises(); await wrapper.get('[data-testid="coupling-retry"]').trigger('click'); await flushPromises()
    fetch.mockRejectedValueOnce(new Error('Matrix unavailable'))
    await wrapper.get('[data-testid="coupling-pair"]').trigger('click'); await flushPromises(); await wrapper.get('[data-testid="coupling-detail-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="coupling-matrix"]').exists()).toBe(true)
    fetch.mockRejectedValueOnce(new Error('Export unavailable'))
    await wrapper.get('[data-testid="coupling-export"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('Export unavailable')
    const create = vi.fn(() => 'blob:coupling'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.get('[data-testid="coupling-export-retry"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('limit=all&generation=one'); expect(click).toHaveBeenCalledOnce(); expect(revoke).toHaveBeenCalledWith('blob:coupling')
    data.pairs = []; data.eligible_pairs = 0
    await wrapper.getComponent('[data-testid="coupling-population"]').setValue('in-progress'); await flushPromises()
    expect(wrapper.text()).toContain('No criterion pairs meet these filters'); expect(wrapper.find('[data-testid="coupling-plot"]').exists()).toBe(false)
  })
  it('supports keyboard chart exploration and names undefined association values', async () => {
    const wrapper = mount(CouplingPlot, { props: { pairs: [pair(), pair('b:c', null)], label: id => id, selected: 'a:b' }, attachTo: document.body }); wrappers.push(wrapper)
    const points = wrapper.findAll('[role="button"]')
    await points[0]!.trigger('focus'); await points[0]!.trigger('keydown', { key: 'ArrowRight' })
    expect(document.activeElement).toBe(points[1]!.element)
    await points[1]!.trigger('keydown', { key: 'Enter' }); expect(wrapper.emitted('select')?.[0]?.[0]).toHaveProperty('id', 'b:c')
    await points[1]!.trigger('keydown', { key: 'Home' }); expect(document.activeElement).toBe(points[0]!.element)
    await points[0]!.trigger('keydown', { key: 'End' }); expect(document.activeElement).toBe(points[1]!.element)
    await points[1]!.trigger('keydown', { key: 'ArrowLeft' }); await points[0]!.trigger('keydown', { key: ' ' })
    await points[1]!.trigger('mouseenter'); expect(wrapper.text()).toContain('undefined')
    await wrapper.get('[data-testid="plot-zoom"]').trigger('click'); expect(wrapper.get('[data-testid="axis-description"]').text()).toContain('Focused association scale (phi)')
    await wrapper.get('[data-testid="plot-zoom"]').trigger('click'); expect(wrapper.get('[data-testid="axis-description"]').text()).toContain('Opposite answers')
    await points[0]!.trigger('keydown', { key: 'Tab' })
    const matrixData = detail(); matrixData.pair.phi = null; matrixData.pair.agreement_percent = null; matrixData.pair.conditional.b_met_given_a_met = null; matrixData.pair.a_definition.wording = undefined; matrixData.pair.b_definition.wording!.push({ level: 'silver', description: 'Stricter requirement.' })
    const matrixWrapper = mount(CouplingDetailView, { props: { detail: matrixData } }); wrappers.push(matrixWrapper)
    expect(matrixWrapper.text()).toContain('Stricter requirement.'); expect(matrixWrapper.text()).toContain('φ undefined')
  })
})

describe('coupling request lifecycle', () => {
  interface Pending { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
  let requests: Pending[]
  const flush = async () => { await flushPromises(); await nextTick() }
  async function respond(index: number, data: unknown) { requests[index]!.resolve(response(data)); await flush() }
  function start() {
    let state!: ReturnType<typeof useCouplingFindings>
    const wrapper = mount(defineComponent({ setup() { state = useCouplingFindings(); return () => null } })); wrappers.push(wrapper); return state
  }
  beforeEach(() => { requests = []; vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => requests.push({ url, signal: options.signal, resolve, reject })))) })
  it('rejects stale summary responses/errors and preserves filters on a requested refresh', async () => {
    const state = start()
    void state.exportCsv(); state.more(); state.retryEvidence(); void state.loadDetail(); expect(requests).toHaveLength(1)
    state.selection.value.population = 'badge'; await nextTick(); expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, summary()); expect(state.result.value).toBeNull()
    state.selection.value.min_n = 200; await nextTick(); requests[1]!.reject(new Error('Old failure')); await flush(); expect(state.error.value).toBe('')
    await respond(2, summary()); void state.loadSummary(); await nextTick(); expect(requests[3]!.url).toContain('population=badge'); expect(requests[3]!.url).toContain('min_n=200')
    await respond(3, summary())
  })
  it('pins and checks both detail and evidence; stale pair responses cannot replace current selections', async () => {
    const state = start(); await respond(0, summary()); state.openPair(pair())
    expect(requests[1]!.url).toContain('generation=one'); expect(requests[2]!.url).toContain('generation=one')
    const changed = { ...summary().snapshot, generation: 'two' }
    await respond(1, { ...detail(), snapshot: changed }); await respond(2, { ...page(), snapshot: changed })
    expect(state.detailError.value).toContain('Reload the page'); expect(state.evidenceError.value).toContain('Reload the page')
    state.openPair(pair()); state.openPair(pair('b:c')); expect(requests[3]!.signal?.aborted).toBe(true)
    requests[3]!.reject(new Error('Old detail')); requests[4]!.reject(new Error('Old evidence')); await flush()
    expect(state.detailError.value).toBe(''); expect(state.evidenceError.value).toBe('')
    state.closePair(); await respond(5, detail()); await respond(6, page()); expect(state.detail.value).toBeNull(); expect(state.projects.value).toEqual([])
  })
  it('prevents duplicate pages, retries first pages, rejects changed exports and aborts exports on refresh/disposal', async () => {
    const state = start(); await respond(0, summary()); state.openPair(pair()); await respond(1, detail())
    requests[2]!.reject(new Error('First page')); await flush(); state.retryEvidence(); expect(requests[3]!.url).toContain('after=0'); await respond(3, page())
    state.more(); state.more(); expect(requests).toHaveLength(5); await respond(4, page(2, false)); state.more(); expect(state.projects.value.map(row => row.id)).toEqual([1, 2])
    void state.exportCsv(); await respond(5, { ...summary(), snapshot: { ...summary().snapshot, generation: 'two' } }); expect(state.exportError.value).toContain('Reload the page')
    void state.exportCsv(); state.selection.value.scope = 'cross-level'; await nextTick(); expect(requests[6]!.signal?.aborted).toBe(true); await respond(6, summary()); expect(state.exportBusy.value).toBe(false)
    await respond(7, summary()); void state.exportCsv(); state.openPair(pair()); wrappers[0]!.unmount(); wrappers = []
    expect(requests[8]!.signal?.aborted).toBe(true); expect(requests[9]!.signal?.aborted).toBe(true); expect(requests[10]!.signal?.aborted).toBe(true)
    for (const index of [8, 9, 10]) requests[index]!.reject(new Error('Disposed'))
    await flush(); expect(state.exportError.value).toBe(''); expect(state.detailError.value).toBe('')
  })
})
