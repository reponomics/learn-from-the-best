import { FINDING_TABLE_LIMITS } from './finding-display'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { confidenceLabel, mappingCsv, mappingRows, useMappingFindings } from './mapping-findings'
import type { MappingPair, MappingPairResult, MappingProjectPage, MappingResult } from './mapping-findings-types'
import MappingFindings from './components/MappingFindings.vue'
import MappingEvidence from './components/MappingEvidence.vue'
import MappingDetail from './components/MappingDetail.vue'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('./finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

function pair(id = 'branch', disagree = 145, agree = 95): MappingPair {
  return { id, source: { id: `osps_${id}`, label: `OSPS-${id}`, description: 'Prevent direct commits to the primary branch.', levels: ['baseline-1'] },
    target: { id: id === 'branch' ? 'two_person_review' : `target_${id}`, label: id === 'branch' ? 'two_person_review' : `target_${id}`, description: 'Review modifications before release.', levels: ['gold'], wording: [{ level: 'gold', description: 'Review modifications before release.' }] },
    rules: [{ source_status: 'Met', target_status: 'Met', confidence: 1 }, { source_status: 'Unmet', target_status: 'Unmet', confidence: 2 }, { source_status: 'N/A', target_status: 'N/A', confidence: 0 }],
    counts: { population: 956, marked_excluded: 0, no_source: 100, skipped: 10, missing_target: 521, comparable: agree + disagree, agree, disagree, marked: 20 },
    agreement_percent: 100 * agree / (agree + disagree), disagreement_percent: 100 * disagree / (agree + disagree) }
}
function summary(): MappingResult {
  return { snapshot: { sha256: 'snapshot-hash', acquired_at: '2026-12-01T04:18:33Z', acquisition_started_at: '2026-12-01T04:00:00Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T10:01:02Z', projects: 14662, mapping_revision: 'pinned-revision', generation: 'generation-one' },
    selection: { population: 'baseline', confidence: 1, reuse: 'all' }, population: { all: 14662, baseline: 956, selected: 956 },
    pairs: [pair(), pair('license', 0, 749), ...Array.from({ length: FINDING_TABLE_LIMITS.mappings }, (_, i) => pair(`other${i}`, 0, 0))] }
}
function detail(row = pair()): MappingPairResult {
  return { snapshot: summary().snapshot, selection: summary().selection,
    pair: { ...row, matrix: { statuses: ['Met', 'Unmet', 'N/A', '?'], cells: [[95, 144, 0, 521], [1, 0, 0, 0], [0, 0, 0, 10], [0, 0, 0, 185]] } } }
}
function page(id = 101, more = true): MappingProjectPage {
  return { snapshot: summary().snapshot, projects: [{ id, name: 'Example project', repo_url: 'https://example.org/repo', source_url: `https://www.bestpractices.dev/en/projects/${id}`,
    source: { status: 'Met', text: 'Branch protection is enabled. <script>untrusted</script>' }, target: { status: 'Unmet', text: 'No second maintainer. [osps_branch]' },
    expected: 'Met', confidence: 1, outcome: 'disagree', marked: true }], total: 145, has_more: more, next_after: id }
}
let wrappers: VueWrapper[]
beforeEach(() => { wrappers = [] })
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })
const response = (data: unknown) => ({ ok: true, json: async () => data })

it('renders mapping wording with level-specific URL requirements and a legacy fallback', () => {
  const selected = pair()
  selected.source.met_url_required = true
  selected.target.levels = ['silver', 'gold']
  selected.target.wording = [
    { level: 'silver', description: 'Silver review.', met_url_required: false },
    { level: 'gold', description: 'Gold review.', met_url_required: true },
  ]
  const wrapper = mount(MappingDetail, { props: { pair: selected, detail: null, busy: false, error: '' } })
  wrappers.push(wrapper)
  const sections = wrapper.get('[data-testid="criterion-comparison"]').findAll('section')
  expect(sections[0]!.text()).toContain('Prevent direct commits to the primary branch. (URL required)')
  const variants = sections[1]!.findAll('div')
  expect(variants[0]!.text()).toContain('Silver review.')
  expect(variants[0]!.text()).not.toContain('(URL required)')
  expect(variants[1]!.text()).toContain('Gold review. (URL required)')
})

describe('mapping table helpers', () => {
  it('reverses primary counts while keeping tie IDs stable and retaining the source order', () => {
    const rows = [pair('z', 9, 2), pair('b', 1, 2), pair('a', 1, 2)]
    expect(mappingRows(rows, '', 'disagree', 'ascending').map(item => item.id)).toEqual(['a', 'b', 'z'])
    expect(mappingRows(rows, '', 'disagree', 'descending').map(item => item.id)).toEqual(['z', 'a', 'b'])
    expect(mappingRows(rows, 'osps_b', 'disagree', 'ascending').map(item => item.id)).toEqual(['b'])
    expect(rows.map(item => item.id)).toEqual(['z', 'b', 'a'])
  })
  it('filters descriptions and identifiers, sorts independently, and exports selection and provenance', () => {
    const result = summary()
    expect(mappingRows(result.pairs, ' DIRECT ', 'disagree')[0]!.id).toBe('branch')
    expect(mappingRows(result.pairs, 'license', 'agree').map(row => row.id)).toEqual(['license'])
    expect(mappingRows(result.pairs, '', 'comparable')[0]!.id).toBe('license')
    expect(mappingRows([pair('b', 2), pair('a', 2)], '', 'disagree').map(row => row.id)).toEqual(['a', 'b'])
    const special = pair('=SUM("a")')
    special.source.id = '=SUM("a")'; special.disagreement_percent = null
    const exported = [special]
    const csv = mappingCsv(result, exported)
    expect(csv.trimEnd().split('\r\n').slice(1)).toHaveLength(exported.length)
    expect(csv).toContain('"\'=SUM(""a"")"')
    expect(csv).toContain('"baseline","1","all","956","240","95","145",""')
    expect(csv).toContain('"snapshot-hash","pinned-revision"')
    expect(confidenceLabel(null)).toBe('No inference')
  })
})

describe('mapping findings view', () => {
  let current: MappingResult, comparison: MappingPairResult, evidence: MappingProjectPage, fetch: ReturnType<typeof vi.fn>
  function start() { const wrapper = mount(MappingFindings, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
  beforeEach(() => {
    current = summary(); comparison = detail(); evidence = page()
    fetch = vi.fn(async (url: string) => {
      if (url.startsWith('/api/mapping-finding-projects')) return response(evidence)
      if (url.startsWith('/api/mapping-pair')) return response(comparison)
      return response(current)
    })
    vi.stubGlobal('fetch', fetch)
  })
  it('reverses all sortable counts and orders the chart and filtered export consistently', async () => {
    current.pairs = [pair('high', 9, 9), pair('low', 1, 1), pair('middle', 5, 5)]
    const wrapper = start(); await flushPromises()
    const names = () => wrapper.findAll('[data-testid="mapping-table"] [data-testid="baseline-reference"]').map(cell => cell.text())
    for (const column of ['disagree', 'comparable', 'agree']) {
      const header = wrapper.get(`[data-testid="mapping-sort-${column}"]`)
      const button = header.get('button')
      if (header.attributes('aria-sort') === 'none') await button.trigger('click')
      expect(header.attributes('aria-sort')).toBe('descending')
      expect(names()).toEqual(['OSPS-high', 'OSPS-middle', 'OSPS-low'])
      expect(button.attributes('aria-label')).toContain('ascending')
      await button.trigger('click')
      expect(header.attributes('aria-sort')).toBe('ascending')
      expect(button.text()).toContain('↑')
      expect(button.attributes('aria-label')).toContain('descending')
      expect(names()).toEqual(['OSPS-low', 'OSPS-middle', 'OSPS-high'])
      expect(wrapper.get('[data-testid="mapping-chart-select"]').text()).toContain('OSPS-low')
      await button.trigger('click')
      expect(names()).toEqual(['OSPS-high', 'OSPS-middle', 'OSPS-low'])
      await button.trigger('click')
    }
    await wrapper.getComponent('[data-testid="chart-sort"]').setValue('comparable')
    expect(wrapper.get('[data-testid="mapping-sort-comparable"]').attributes('aria-sort')).toBe('descending')
    await wrapper.get('[data-testid="mapping-chart"] [data-testid="chart-sort-direction"]').trigger('click')
    expect(wrapper.get('[data-testid="mapping-sort-comparable"]').attributes('aria-sort')).toBe('ascending')
    expect(names()).toEqual(['OSPS-low', 'OSPS-middle', 'OSPS-high'])
    await wrapper.get('[data-testid="mapping-query"]').setValue('osps_low')
    expect(names()).toEqual(['OSPS-low'])
    expect(fetch).toHaveBeenCalledOnce()
    const csv = mappingCsv(current, mappingRows(current.pairs, '', 'agree', 'ascending'))
    expect(csv.indexOf('"osps_low"')).toBeLessThan(csv.indexOf('"osps_high"'))
  })
  it('keeps mapping rules and matrix counts while hiding project evidence and its controls', async () => {
    features.FINDING_EVIDENCE_ENABLED = false
    const wrapper = start(); await flushPromises()
    expect(wrapper.find('[data-testid^="mapping-inspect-"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="mapping-row"]').text()).toContain('749')
    await wrapper.get('[data-testid="pair-name"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="mapping-matrix"]').text()).toContain('521')
    expect(wrapper.find('[data-testid="mapping-matrix"] button').exists()).toBe(false)
    expect(wrapper.find('[data-testid="mapping-missing-target"]').exists()).toBe(false)
    expect(wrapper.findComponent(MappingEvidence).exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Example project')
    expect(wrapper.text()).not.toContain('Select a cell to inspect')
    expect(fetch.mock.calls.map(([url]) => new URL(url, 'https://example.test').pathname)).toEqual(['/api/mapping-findings', '/api/mapping-pair'])
  })
  it('shows the dated study, filters pairs, changes confidence and populations, and sorts counts', async () => {
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toContain('Reading the mapping analysis')
    await flushPromises()
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01:02 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:00:00 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:18:33 UTC')
    expect(wrapper.text()).toContain('14 mapped criterion pairs across 956 assessments')
    expect(wrapper.get('[data-testid="mapping-row"]').text()).toContain('OSPS-license')
    expect(wrapper.get('[data-testid="mapping-sort-comparable"]').attributes('aria-sort')).toBe('descending')
    expect(wrapper.findAll('[data-testid="mapping-row"]')).toHaveLength(FINDING_TABLE_LIMITS.mappings)
    await wrapper.get('[data-testid="mapping-show-all"]').trigger('click')
    expect(wrapper.findAll('[data-testid="mapping-row"]')).toHaveLength(current.pairs.length)
    await wrapper.get('[data-testid="mapping-show-all"]').trigger('click')
    expect(wrapper.findAll('[data-testid="mapping-row"]')).toHaveLength(FINDING_TABLE_LIMITS.mappings)
    await wrapper.get('[data-testid="mapping-sort-agree"] button').trigger('click')
    expect(wrapper.get('[data-testid="mapping-row"]').text()).toContain('OSPS-license')
    await wrapper.get('[data-testid="mapping-sort-comparable"] button').trigger('click')
    expect(wrapper.get('[data-testid="mapping-sort-comparable"]').attributes('aria-sort')).toBe('descending')
    await wrapper.get('[data-testid="mapping-sort-disagree"] button').trigger('click')
    expect(wrapper.get('[data-testid="mapping-row"]').text()).toContain('OSPS-branch')
    await wrapper.get('[data-testid="mapping-query"]').setValue('license')
    expect(wrapper.findAll('[data-testid="mapping-row"]')).toHaveLength(1)
    await wrapper.get('[data-testid="mapping-query"]').setValue('absent-criterion')
    expect(wrapper.get('[data-testid="mapping-empty"]').text()).toContain('No mapped criteria match')
    await wrapper.get('[data-testid="mapping-empty"] button').trigger('click')
    expect(wrapper.find('[data-testid="mapping-empty"]').exists()).toBe(false)
    await wrapper.getComponent('[data-testid="mapping-population"]').setValue('all'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('population=all')
    await wrapper.getComponent('[data-testid="mapping-confidence"]').setValue(3); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('confidence=3')
    await wrapper.getComponent('[data-testid="mapping-reuse"]').setValue('unmarked'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('reuse=unmarked')
    expect(wrapper.get('[data-testid="reference-note"]').text()).toContain('excluded separately for each criterion pair')
    expect(wrapper.get('[data-testid="mapping-method"]').text()).toContain('not probabilities')
  })
  it('opens rules and original evidence, drills into exact matrix cells, and restores focus', async () => {
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="mapping-inspect-disagree-branch"]')
    ;(trigger.element as HTMLElement).focus()
    await trigger.trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('generation=generation-one&outcome=disagree&after=0')
    expect(wrapper.get('[data-testid="mapping-rules"]').text()).toContain('No proposal')
    expect(wrapper.get('[data-testid="criterion-comparison"]').text()).toContain('Review modifications before release')
    expect(wrapper.get('[data-testid="mapping-matrix"]').text()).toContain('956 assessments')
    expect(wrapper.get('[data-testid="mapping-evidence"]').text()).toContain('Weak confidence')
    expect(wrapper.get('[data-testid="mapping-evidence"]').text()).toContain('bracketed cross-reference')
    expect(wrapper.get('[data-testid="answer-text"]').text()).toContain('<script>untrusted</script>')
    expect(wrapper.findAll('script')).toHaveLength(0)
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('145 assessments; showing 1')
    expect(wrapper.findAll('[data-testid="answer-comparison"] a').map(link => link.attributes('href'))).toEqual([
      'https://www.bestpractices.dev/en/projects/101/baseline-1#osps_branch',
      'https://www.bestpractices.dev/en/projects/101/gold#two_person_review',
    ])
    await wrapper.get('[data-testid="mapping-cell-Met-Unmet"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=all&after=0&source_status=Met&target_status=Unmet')
    expect(wrapper.get('[data-testid="matrix-filter"]').text()).toContain('Baseline Met / Metal Unmet')
    await wrapper.get('[data-testid="mapping-clear-cell"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).not.toContain('source_status')
    await wrapper.get('[data-testid="mapping-missing-target"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=missing_target')
    await wrapper.getComponent('[data-testid="mapping-evidence-filter"]').setValue('agree'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=agree')
    await wrapper.get('[data-testid="close-mapping"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="mapping-detail"]').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
    await wrapper.get('[data-testid="mapping-inspect-agree-license"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=agree')
  })
  it('retries failed pages without losing prior evidence and handles missing explanations and links safely', async () => {
    const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="pair-name"]').trigger('click'); await flushPromises()
    fetch.mockRejectedValueOnce(new Error('Page unavailable'))
    await wrapper.get('[data-testid="mapping-evidence-more"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="mapping-evidence"] [role="alert"]').text()).toContain('Page unavailable')
    evidence = page(202, false)
    evidence.projects[0] = { ...evidence.projects[0]!, name: null, repo_url: 'javascript:alert(1)', source: { status: '?', text: '' }, target: { status: '?', text: null }, expected: null, confidence: 0, marked: false, outcome: 'no_source' }
    await wrapper.get('[data-testid="mapping-evidence-retry"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('after=101')
    expect(wrapper.findAll('[data-testid="mapping-evidence-entry"]')).toHaveLength(2)
    expect(wrapper.text()).toContain('Project 202')
    expect(wrapper.text()).toContain('No status proposal from this source answer')
    expect(wrapper.text()).toContain('No explanation recorded')
    expect(wrapper.findAll('[data-testid="mapping-evidence"] [data-testid="assessment-link"]')).toHaveLength(4)
  })
  it('recovers unavailable summary and detail requests and exports the full filtered ranking', async () => {
    fetch.mockRejectedValueOnce(new Error('Unavailable analysis'))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Unavailable analysis')
    current.pairs[2]!.disagreement_percent = null
    await wrapper.get('[data-testid="mapping-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.findAll('[data-testid="mapping-share"]').some(node => node.text() === '—')).toBe(true)
    fetch.mockRejectedValueOnce(new Error('Unavailable matrix'))
    await wrapper.get('[data-testid="pair-name"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="mapping-detail"] [role="alert"]').text()).toContain('Unavailable matrix')
    comparison.pair.counts.marked_excluded = 3
    current.pairs[0]!.counts.marked_excluded = 3
    await wrapper.get('[data-testid="mapping-detail-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="mapping-matrix"]').exists()).toBe(true)
    const create = vi.fn(() => 'blob:mappings'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.get('[data-testid="export-mappings"]').trigger('click')
    expect(create).toHaveBeenCalledOnce(); expect(click).toHaveBeenCalledOnce()
    expect(revoke).toHaveBeenCalledWith('blob:mappings')
    await wrapper.get('[data-testid="close-mapping"]').trigger('click')
    await wrapper.get('[data-testid="mapping-query"]').setValue('license')
    await wrapper.get('[data-testid="pair-name"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('outcome=agree')
  })
  it('presents loading, empty and singular evidence without claiming a discrepancy', async () => {
    const wrapper = mount(MappingEvidence, { props: { pair: pair(), filter: { outcome: 'all' }, projects: [], busy: true, error: '', total: 0, hasMore: false } })
    wrappers.push(wrapper)
    expect(wrapper.text()).toContain('Opening the assessments')
    await wrapper.setProps({ busy: false })
    expect(wrapper.text()).toContain('No assessments match this selection')
    const projects = page().projects; projects[0]!.outcome = 'custom-outcome'
    await wrapper.setProps({ total: 1, projects, hasMore: true, busy: false })
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('1 assessment')
    expect(wrapper.text()).toContain('custom-outcome')
    await wrapper.setProps({ busy: true })
    expect(wrapper.get('[data-testid="mapping-evidence-more"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="mapping-evidence-more"]').text()).toBe('Loading assessments…')
  })
})

describe('mapping request lifecycle', () => {
  interface Pending { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
  let requests: Pending[]
  const flush = async () => { await flushPromises(); await nextTick() }
  async function respond(index: number, data: unknown) { requests[index]!.resolve(response(data)); await flush() }
  function start() {
    let state!: ReturnType<typeof useMappingFindings>
    const wrapper = mount(defineComponent({ setup() { state = useMappingFindings(); return () => null } }))
    wrappers.push(wrapper); return state
  }
  beforeEach(() => {
    requests = []
    vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => { requests.push({ url, signal: options.signal, resolve, reject }) })))
  })
  it('ignores stale summaries and errors while switching population or confidence', async () => {
    const state = start()
    state.selection.value.population = 'all'; await nextTick()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, summary()); expect(state.result.value).toBeNull()
    state.selection.value.confidence = 3; await nextTick()
    requests[1]!.reject(new Error('Stale failure')); await flush()
    expect(state.error.value).toBe(''); expect(state.busy.value).toBe(true)
    await respond(2, summary()); expect(state.result.value).not.toBeNull()
  })
  it('pins detail and evidence generations and rejects changed snapshots', async () => {
    const state = start(); await respond(0, summary())
    state.openPair(pair(), 'disagree')
    expect(requests[1]!.url).toContain('generation=generation-one')
    expect(requests[2]!.url).toContain('generation=generation-one')
    const changed = { ...summary().snapshot, generation: 'generation-two' }
    await respond(1, { ...detail(), snapshot: changed })
    await respond(2, { ...page(), snapshot: changed })
    expect(state.detail.value).toBeNull(); expect(state.projects.value).toEqual([])
    expect(state.detailError.value).toContain('Reload the page')
    expect(state.evidenceError.value).toContain('Reload the page')
  })
  it('cancels stale detail and evidence across pair changes, close, and disposal', async () => {
    const state = start(); await respond(0, summary())
    state.openPair(pair(), 'disagree'); state.openPair(pair('license'), 'agree')
    expect(requests[1]!.signal?.aborted).toBe(true); expect(requests[2]!.signal?.aborted).toBe(true)
    requests[1]!.reject(new Error('Stale detail')); requests[2]!.reject(new Error('Stale evidence')); await flush()
    expect(state.detailError.value).toBe(''); expect(state.evidenceError.value).toBe('')
    state.closePair(); await respond(3, detail()); await respond(4, page())
    expect(state.detail.value).toBeNull(); expect(state.projects.value).toEqual([])
    state.openPair(pair(), 'disagree'); wrappers[0]!.unmount(); wrappers = []
    expect(requests[5]!.signal?.aborted).toBe(true); expect(requests[6]!.signal?.aborted).toBe(true)
    requests[5]!.reject(new Error('Disposed')); requests[6]!.reject(new Error('Disposed')); await flush()
    expect(state.detailError.value).toBe(''); expect(state.evidenceError.value).toBe('')
  })
  it('retries first pages, prevents duplicate pagination, and refreshes without resetting filters', async () => {
    const state = start()
    requests[0]!.reject(new Error('Unavailable')); await flush()
    expect(state.error.value).toBe('Unavailable')
    void state.loadSummary(); await respond(1, summary())
    state.more(); state.retryEvidence(); void state.loadDetail(); expect(requests).toHaveLength(2)
    state.openPair(pair(), 'disagree'); await respond(2, detail())
    requests[3]!.reject(new Error('First page failed')); await flush()
    state.retryEvidence(); expect(requests[4]!.url).toContain('after=0')
    await respond(4, page())
    state.more(); state.more(); expect(requests).toHaveLength(6)
    await respond(5, page(202, false)); expect(state.projects.value.map(row => row.id)).toEqual([101, 202])
    state.more(); expect(requests).toHaveLength(6)
    state.selection.value.population = 'all'; await nextTick(); await respond(6, summary())
    void state.loadSummary(); await nextTick()
    expect(requests[7]!.url).toContain('population=all')
    expect(state.selected.value).toBeNull()
    await respond(7, summary())
  })
})
