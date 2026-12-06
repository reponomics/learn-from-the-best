import { FINDING_TABLE_LIMITS } from './finding-display'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, type EffectScope } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { languageCsv, languageLevels, languageRows, useLanguageFindings } from './language-findings'
import type { LanguageFindingsResult, LanguageProjectPage, LanguageRow } from './language-findings-types'
import LanguageFindings from './components/LanguageFindings.vue'
import LanguageEvidence from './components/LanguageEvidence.vue'

function row(id: string, gold = 1, passing = 2): LanguageRow {
  return { id, label: id, levels: {
    passing: { projects: passing, percent: passing, rank: 1 },
    silver: { projects: 0, percent: 0, rank: null },
    gold: { projects: gold, percent: gold, rank: gold ? 1 : null },
  } }
}
function summary(): LanguageFindingsResult {
  return {
    snapshot: { sha256: 'snapshot-hash', acquired_at: '2026-12-01T04:18:33Z', acquisition_started_at: '2026-12-01T04:00:00Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T10:01:02Z', projects: 14662 }, grouping: 'highest',
    cohorts: {
      passing: { projects: 4838, reported: 4750, unknown: 83, none: 5, labels: 355 },
      silver: { projects: 405, reported: 400, unknown: 5, none: 0, labels: 121 },
      gold: { projects: 121, reported: 118, unknown: 3, none: 0, labels: 66 },
    },
    languages: [row('JavaScript', 53, 1576), row('Python', 49, 1960), row('C', 16), row('Go', 16), row('No Gold', 0),
      ...Array.from({ length: FINDING_TABLE_LIMITS.languages }, (_, i) => row(`Language ${i}`))],
  }
}
function page(id = 101, more = true): LanguageProjectPage {
  return { projects: [{ id, name: 'Example project', raw: 'JS, Python (CII estimate), <script>untrusted</script>',
    languages: [{ id: 'javascript', label: 'JavaScript' }], annotations: ['(CII estimate)'],
    source_url: `https://www.bestpractices.dev/en/projects/${id}`, repo_url: 'https://example.org/repo' }],
  total: 53, has_more: more, next_after: id }
}
let wrappers: VueWrapper[], scopes: EffectScope[]
beforeEach(() => { wrappers = []; scopes = []; vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false }))) })
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); scopes.forEach(scope => scope.stop()); vi.unstubAllGlobals(); vi.restoreAllMocks() })
const response = (data: unknown) => ({ ok: true, json: async () => data })

describe('language ranking and CSV', () => {
  it('filters Gold membership and text independently while preserving tied ranks', () => {
    const rows = [row('Python', 1), row('JavaScript', 1), row('C++', 0)]
    expect(languageRows(rows, true, '', 'gold').map(item => item.id)).toEqual(['JavaScript', 'Python'])
    expect(languageRows(rows, false, ' C++ ', 'passing').map(item => item.id)).toEqual(['C++'])
    expect(languageRows(rows, true, '', 'gold').map(item => item.levels.gold.rank)).toEqual([1, 1])
  })
  it('supports both directions and filters while keeping ties deterministic without mutating source rows', () => {
    const rows = [row('Z', 3), row('B', 1), row('A', 1), row('None', 0)]
    expect(languageRows(rows, true, '', 'gold', 'ascending').map(item => item.id)).toEqual(['A', 'B', 'Z'])
    expect(languageRows(rows, true, '', 'gold', 'descending').map(item => item.id)).toEqual(['Z', 'A', 'B'])
    expect(languageRows(rows, false, 'none', 'gold', 'ascending').map(item => item.id)).toEqual(['None'])
    expect(rows.map(item => item.id)).toEqual(['Z', 'B', 'A', 'None'])
  })
  it('exports complete filtered rows with cohort denominators and snapshot provenance, escaping formulas', () => {
    const special = row('=DANGEROUS("quoted")')
    special.levels.silver.percent = null
    const exported = [special, row('-literal')]
    const csv = languageCsv(summary(), exported)
    expect(csv.trimEnd().split('\r\n').slice(1)).toHaveLength(exported.length * languageLevels.length)
    expect(csv).toContain('"\'=DANGEROUS(""quoted"")"')
    expect(csv).toContain('"\'-literal"')
    expect(csv).toContain('"highest","1","1","1","121","3","0","snapshot-hash"')
    expect(csv).toContain('"silver","highest","","0","","405"')
  })
})

describe('language findings view', () => {
  let current: LanguageFindingsResult, evidence: LanguageProjectPage, fetch: ReturnType<typeof vi.fn>
  function start() { const wrapper = mount(LanguageFindings, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
  beforeEach(() => {
    current = summary(); evidence = page()
    fetch = vi.fn(async (url: string) => response(url.startsWith('/api/language-finding-projects') ? evidence : current))
    vi.stubGlobal('fetch', fetch)
  })
  it('toggles every badge column, resets direction for a new column, and keeps the chart in the table order', async () => {
    current.languages = [row('High', 9, 8), row('Low', 1, 2), row('Middle', 5, 4)]
    current.languages.forEach(item => { item.levels.silver.projects = item.levels.gold.projects })
    const wrapper = start(); await flushPromises()
    const names = () => wrapper.findAll('[data-testid="language-label"]').map(cell => cell.text())
    for (const column of ['gold', 'passing', 'silver']) {
      const header = wrapper.get(`[data-testid="language-sort-${column}"]`)
      const button = header.get('button')
      if (header.attributes('aria-sort') === 'none') await button.trigger('click')
      expect(header.attributes('aria-sort')).toBe('descending')
      expect(names()).toEqual(['High', 'Middle', 'Low'])
      expect(button.attributes('aria-label')).toContain('ascending')
      await button.trigger('click')
      expect(header.attributes('aria-sort')).toBe('ascending')
      expect(button.text()).toContain('↑')
      expect(button.attributes('aria-label')).toContain('descending')
      expect(names()).toEqual(['Low', 'Middle', 'High'])
      expect(wrapper.findAll('[data-testid="language-chart"] [data-testid="chart-label"]').map(label => label.text())).toEqual(names())
      await button.trigger('click')
      expect(header.attributes('aria-sort')).toBe('descending')
      expect(names()).toEqual(['High', 'Middle', 'Low'])
      await button.trigger('click')
    }
    await wrapper.getComponent('[data-testid="chart-sort"]').setValue('passing')
    expect(wrapper.get('[data-testid="language-sort-passing"]').attributes('aria-sort')).toBe('descending')
    await wrapper.get('[data-testid="language-chart"] [data-testid="chart-sort-direction"]').trigger('click')
    expect(wrapper.get('[data-testid="language-sort-passing"]').attributes('aria-sort')).toBe('ascending')
    expect(names()).toEqual(['Low', 'Middle', 'High'])
    await wrapper.get('[data-testid="language-query"]').setValue('Low')
    expect(names()).toEqual(['Low'])
    expect(fetch).toHaveBeenCalledOnce()
  })
  it('shows a dated comparison with all denominators and explicit interpretations', async () => {
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toContain('Reading the language analysis')
    await flushPromises()
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:00:00 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:18:33 UTC')
    expect(wrapper.text()).toContain('121 Gold projects, of which 118 have a language entry')
    expect(wrapper.text()).toContain('66 distinct recorded labels')
    expect(wrapper.get('[data-testid="language-row"]').text()).toContain('JavaScript')
    expect(wrapper.get('[data-testid="language-table"] thead').text()).toContain('4,838 projects')
    expect(wrapper.findAll('[data-testid="language-row"]')).toHaveLength(FINDING_TABLE_LIMITS.languages)
    expect(wrapper.get('[data-testid="table-note"]').text()).toContain('including missing language entries')
    expect(wrapper.get('[data-testid="table-note"]').text()).toContain('Equal counts share a rank')
    expect(wrapper.get('[data-testid="language-method"]').text()).toContain('“-(None)” remain separate labels')
    expect(wrapper.get('[data-testid="language-method"]').text()).not.toContain('snapshot-hash')
    await wrapper.get('[data-testid="language-show-all"]').trigger('click')
    expect(wrapper.findAll('[data-testid="language-row"]')).toHaveLength(current.languages.filter(row => row.levels.gold.projects > 0).length)
    await wrapper.get('[data-testid="language-show-all"]').trigger('click')
    expect(wrapper.findAll('[data-testid="language-row"]')).toHaveLength(FINDING_TABLE_LIMITS.languages)
    await wrapper.get('[data-testid="language-sort-passing"] button').trigger('click')
    expect(wrapper.get('[data-testid="language-row"]').text()).toContain('Python')
    expect(wrapper.get('[data-testid="language-sort-passing"]').attributes('aria-sort')).toBe('descending')
    await wrapper.get('[data-testid="language-query"]').setValue('No Gold')
    expect(wrapper.get('[data-testid="language-empty"]').text()).toContain('No language labels match')
    await wrapper.getComponent('[data-testid="language-scope"]').setValue(false)
    expect(wrapper.findAll('[data-testid="language-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="language-row"]').text()).toContain('Unranked')
    await wrapper.get('[data-testid="language-query"]').setValue('missing')
    await wrapper.get('[data-testid="language-empty"] button').trigger('click')
    expect(wrapper.find('[data-testid="language-empty"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="language-query"]').element).toHaveProperty('value', '')
    await wrapper.getComponent('[data-testid="grouping-control"]').setValue('cumulative'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('grouping=cumulative')
    expect(wrapper.get('[data-testid="grouping-note"]').text()).toContain('Badge groups overlap')
  })
  it('opens original evidence, paginates with retry, escapes text, and restores focus', async () => {
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="language-inspect-JavaScript-gold"]')
    ;(trigger.element as HTMLElement).focus()
    await trigger.trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('level=gold&language=JavaScript&after=0')
    expect(wrapper.get('[data-testid="raw-language"]').text()).toContain('<script>untrusted</script>')
    expect(wrapper.findAll('script')).toHaveLength(0)
    expect(wrapper.get('[data-testid="annotation-note"]').text()).toContain('(CII estimate)')
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('53 assessments; showing 1')
    expect(wrapper.get('[data-testid="assessment-link"]').attributes('href')).toBe('https://www.bestpractices.dev/en/projects/101')
    fetch.mockRejectedValueOnce(new Error('Page unavailable'))
    await wrapper.get('[data-testid="language-evidence-more"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="language-evidence"] [role="alert"]').text()).toContain('Page unavailable')
    evidence = page(200, false); evidence.projects[0]!.name = null; evidence.projects[0]!.raw = null
    evidence.projects[0]!.repo_url = 'javascript:alert(1)'; evidence.projects[0]!.annotations = []
    await wrapper.get('[data-testid="language-evidence-retry"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('after=101')
    expect(wrapper.findAll('[data-testid="evidence-entry"]')).toHaveLength(2)
    expect(wrapper.text()).toContain('Project 200')
    expect(wrapper.text()).toContain('No language entry provided.')
    expect(wrapper.findAll('[data-testid="assessment-link"]')).toHaveLength(2)
    await wrapper.get('[data-testid="close-evidence"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="language-evidence"]').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
    await wrapper.get('[data-testid="language-unknown-passing"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('language=%40unknown')
    await wrapper.get('[data-testid="language-none-passing"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('language=%40none')
  })
  it('handles unavailable analysis, empty cohorts, and snapshot-tagged export', async () => {
    fetch.mockRejectedValueOnce(new Error('Unavailable snapshot'))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Unavailable snapshot')
    current.cohorts.silver = { projects: 0, reported: 0, unknown: 0, none: 0, labels: 0 }
    current.languages.forEach(item => { item.levels.silver.percent = null })
    await wrapper.get('[data-testid="language-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="language-cell-silver"] [data-testid="language-share"]').text()).toBe('—')
    const create = vi.fn(() => 'blob:languages'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.get('[data-testid="export-languages"]').trigger('click')
    expect(create).toHaveBeenCalledOnce(); expect(click).toHaveBeenCalledOnce()
    expect(revoke).toHaveBeenCalledWith('blob:languages')
    await wrapper.getComponent('[data-testid="language-scope"]').setValue(false)
    await wrapper.get('[data-testid="export-languages"]').trigger('click')
    expect(create).toHaveBeenCalledTimes(2)
  })
  it('presents loading, empty, singular, and cumulative evidence states', async () => {
    const wrapper = mount(LanguageEvidence, { props: { selected: { id: 'c++', label: 'C++', level: 'gold' }, grouping: 'highest', projects: [], busy: true, error: '', total: 0, hasMore: false } })
    wrappers.push(wrapper)
    expect(wrapper.text()).toContain('Opening the assessments')
    await wrapper.setProps({ busy: false })
    expect(wrapper.text()).toContain('No assessments match')
    await wrapper.setProps({ total: 1, projects: page().projects, grouping: 'cumulative' })
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('1 assessment')
    expect(wrapper.text()).toContain('At least Gold')
    await wrapper.setProps({ busy: true, hasMore: true })
    expect(wrapper.get('[data-testid="language-evidence-more"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="language-evidence-more"]').text()).toBe('Loading assessments…')
  })
})

describe('language request lifecycle', () => {
  interface Pending { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
  let requests: Pending[]
  const flush = async () => { await flushPromises(); await nextTick() }
  async function respond(index: number, data: unknown) { requests[index]!.resolve(response(data)); await flush() }
  function start() { const scope = effectScope(); scopes.push(scope); return scope.run(useLanguageFindings)! }
  const selected = { id: 'javascript', label: 'JavaScript', level: 'gold' as const }
  beforeEach(() => {
    requests = []
    vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => {
      requests.push({ url, signal: options.signal, resolve, reject })
    })))
  })
  it('ignores stale summary responses and failures across grouping changes', async () => {
    const state = start()
    state.grouping.value = 'cumulative'; await nextTick()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, summary()); expect(state.result.value).toBeNull()
    state.grouping.value = 'highest'; await nextTick()
    requests[1]!.reject(new Error('Stale failure')); await flush()
    expect(state.error.value).toBe(''); expect(state.busy.value).toBe(true)
    await respond(2, summary()); expect(state.result.value).not.toBeNull()
  })
  it('ignores stale evidence when changing labels, closing, or switching grouping', async () => {
    const state = start(); await respond(0, summary())
    state.openEvidence(selected); state.openEvidence({ ...selected, id: 'python' })
    expect(requests[1]!.signal?.aborted).toBe(true)
    requests[1]!.reject(new Error('Stale evidence')); await flush()
    expect(state.evidenceError.value).toBe(''); expect(state.evidenceBusy.value).toBe(true)
    state.closeEvidence(); await respond(2, page())
    expect(state.projects.value).toEqual([])
    state.openEvidence(selected)
    state.grouping.value = 'cumulative'; await nextTick()
    expect(requests[3]!.signal?.aborted).toBe(true)
    await respond(3, page()); expect(state.selected.value).toBeNull()
    await respond(4, summary())
  })
  it('retries first-page evidence and refuses duplicate load-more requests', async () => {
    const state = start(); await respond(0, summary())
    state.more(); expect(requests).toHaveLength(1)
    state.retryEvidence(); expect(requests).toHaveLength(1)
    state.openEvidence(selected); requests[1]!.reject(new Error('Failed')); await flush()
    expect(state.evidenceError.value).toBe('Failed')
    state.retryEvidence(); expect(requests[2]!.url).toContain('after=0')
    await respond(2, page())
    state.more(); state.more(); expect(requests).toHaveLength(4)
    await respond(3, page(200, false))
    expect(state.projects.value.map(item => item.id)).toEqual([101, 200])
    state.more(); expect(requests).toHaveLength(4)
  })
  it('cancels requests when disposed and retries summary failures', async () => {
    const state = start(); requests[0]!.reject(new Error('Unavailable')); await flush()
    expect(state.error.value).toBe('Unavailable')
    void state.loadSummary(); await respond(1, summary())
    state.openEvidence(selected); scopes[0]!.stop()
    expect(requests[1]!.signal?.aborted).toBe(true)
    expect(requests[2]!.signal?.aborted).toBe(true)
    requests[2]!.reject(new Error('Disposed')); await flush()
    expect(state.evidenceError.value).toBe('')
  })
})
