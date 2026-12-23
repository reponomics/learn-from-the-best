import { FINDING_TABLE_LIMITS } from './finding-display'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, type EffectScope } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { languageCsv, languageLevels, languageRows, useLanguageFindings } from './language-findings'
import type { LanguageFindingsResult, LanguageProjectPage, LanguageRow } from './language-findings-types'
import LanguageFindings from './components/LanguageFindings.vue'
import LanguageEvidence from './components/LanguageEvidence.vue'
import { leadingLanguages } from './language-story'
import { readSharedSearch } from './search-sharing'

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

describe('short language finding', () => {
  let current: LanguageFindingsResult, fetch: ReturnType<typeof vi.fn>
  function start() { const wrapper = mount(LanguageFindings, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
  beforeEach(() => {
    current = summary()
    current.languages = [row('javascript', 53, 1576), row('shell', 52, 2217), row('python', 49, 1960), row('rust', 10, 463)]
    const labels = ['JavaScript', 'Shell', 'Python', 'Rust'], silver = [159, 223, 198, 74]
    current.languages.forEach((item, i) => { item.label = labels[i]!; item.levels.silver.projects = silver[i]! })
    fetch = vi.fn(async () => response(current))
    vi.stubGlobal('fetch', fetch)
  })

  it('opens with three independent rankings and exact shares before any control', async () => {
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toBe('Reading the language counts…')
    await flushPromises()
    expect(wrapper.get('h2').text()).toBe('Languages across badge levels')
    const ranking = wrapper.get('[data-testid="gold-languages"]')
    expect(ranking.findAll('.share-label').map(label => label.text())).toEqual(['JavaScript', 'Shell', 'Python'])
    expect(ranking.findAll('.share-value').map(label => label.text())).toEqual(['43.8%', '43.0%', '40.5%'])
    expect(ranking.text()).toContain('53 of 121')
    for (const level of ['passing', 'silver']) {
      const chart = wrapper.get(`[data-testid="${level}-languages"]`)
      expect(chart.findAll('.share-label').map(label => label.text())).toEqual(['Shell', 'Python', 'JavaScript'])
      expect(chart.findAll('.share-value').map(label => label.text())).toEqual(level === 'passing'
        ? ['45.8%', '40.5%', '32.6%'] : ['55.1%', '48.9%', '39.3%'])
    }
    expect(wrapper.get('#language-comparison-title').text()).toBe('Compare a language')
    expect(wrapper.get('[data-testid="language-badge-silver"]').text()).toContain('55.1%')
    expect(wrapper.get('[data-testid="language-badge-silver"]').text()).toContain('223 of 405')
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01:02 UTC')
    expect(wrapper.text()).toContain('including those with no language entry')
    expect(wrapper.find('table').exists()).toBe(false)
    expect(wrapper.find('[data-testid="language-evidence"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="grouping-control"]').exists()).toBe(false)
    expect(fetch).toHaveBeenCalledOnce()
    expect(fetch.mock.calls[0]![0]).toBe('/api/language-findings?grouping=highest')
    expect(wrapper.html().indexOf('gold-languages')).toBeLessThan(wrapper.html().indexOf('story-language'))
  })

  it('compares another language without another request and links each highest-badge group', async () => {
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="story-language"]').setValue('rust')
    expect(wrapper.get('[data-testid="language-badges"]').attributes('aria-label')).toBe('Rust by highest badge')
    expect(wrapper.get('[data-testid="language-badge-passing"]').text()).toContain('9.6%')
    expect(wrapper.get('[data-testid="language-badge-silver"]').text()).toContain('18.3%')
    expect(wrapper.get('[data-testid="language-badge-gold"]').text()).toContain('8.3%')
    for (const level of ['passing', 'silver', 'gold']) {
      const link = wrapper.get(`[data-testid="language-badge-${level}"] a`)
      const selection = { language: { id: 'rust', label: 'Rust' }, level }
      expect(readSharedSearch(link.attributes('href')!)?.filters).toMatchObject({
        languages: [{ id: 'rust' }], metal: level === 'passing' ? [100, 199] : level === 'silver' ? [200, 299] : [300, 300],
      })
      expect(link.attributes('aria-label')).toContain('Rust')
      await link.trigger('click', { ctrlKey: true })
      expect(wrapper.emitted('language-responses')?.length ?? 0).toBe(['passing', 'silver', 'gold'].indexOf(level))
      await link.trigger('click')
      expect(wrapper.emitted('language-responses')?.at(-1)).toEqual([selection])
    }
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('preserves ties, escapes labels, and chooses a fallback language', async () => {
    current.languages = [row('Alpha', 9, 20), row('Beta', 8), row('<script>unsafe</script>', 7), row('Delta', 7), row('Zero', 0)]
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="gold-languages"]').findAll('.share-row')).toHaveLength(4)
    expect(wrapper.get('[data-testid="gold-languages"]').text()).toContain('<script>unsafe</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.find('[data-testid="language-observation"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="language-badges"]').attributes('aria-label')).toBe('Alpha by highest badge')
    expect(leadingLanguages([], 'gold')).toEqual([])
    expect(leadingLanguages([row('One', 2)], 'gold')).toHaveLength(1)
  })

  it('ranks each level independently, includes third-place ties, and excludes zero counts', () => {
    const rows = [row('Passing only', 0, 20), row('Gold only', 10, 0), row('Third A', 0, 3),
      row('Second', 2, 10), row('Third B', 0, 3), row('Zero', 0, 0)]
    rows[2]!.levels.silver.projects = 12
    expect(leadingLanguages(rows, 'passing').map(item => item.id)).toEqual(['Passing only', 'Second', 'Third A', 'Third B'])
    expect(leadingLanguages(rows, 'silver').map(item => item.id)).toEqual(['Third A'])
    expect(leadingLanguages(rows, 'gold').map(item => item.id)).toEqual(['Gold only', 'Second'])
    expect(leadingLanguages([row('Zero', 0, 0)], 'passing')).toEqual([])
    expect(rows[0]!.id).toBe('Passing only')
  })

  it('recovers from a failed request and distinguishes no members from no matching language', async () => {
    fetch.mockRejectedValueOnce(new Error('Unavailable snapshot'))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Unavailable snapshot')
    current.cohorts.silver = { projects: 0, reported: 0, unknown: 0, none: 0, labels: 0 }
    current.languages.forEach(item => { item.levels.silver.projects = 0; item.levels.gold.projects = 0 })
    await wrapper.get('[data-testid="language-retry"]').trigger('click'); await flushPromises()
    const silver = wrapper.get('[data-testid="language-badge-silver"]')
    expect(silver.text()).toContain('—')
    expect(silver.text()).toContain('No projects in this group')
    expect(silver.find('.study-chart-track i').exists()).toBe(false)
    const gold = wrapper.get('[data-testid="language-badge-gold"]')
    expect(gold.text()).toContain('0.0%')
    expect(gold.text()).toContain('No projects list this entry')
    expect(gold.find('a').exists()).toBe(false)
    expect(wrapper.get('[data-testid="gold-languages"] [data-testid="language-empty"]').text()).toContain('No recorded languages')
  })

  it('handles an empty publication or languages only outside Gold', async () => {
    current.languages = []; current.cohorts.gold.projects = 0
    const wrapper = start(); await flushPromises()
    expect(wrapper.find('[data-testid="language-badges"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="language-empty"]').exists()).toBe(true)
    wrapper.unmount()
    current.languages = [row('outside-gold', 0, 4)]
    const fallback = start(); await flushPromises()
    expect(fallback.get('[data-testid="language-badges"]').attributes('aria-label')).toBe('outside-gold by highest badge')
    expect(fallback.get('[data-testid="language-badge-passing"]').text()).toContain('4 of 4,838')
  })
})

describe('retained language evidence component', () => {
  it('presents loading, retry, empty and cumulative states and escapes recorded entries', async () => {
    const wrapper = mount(LanguageEvidence, { props: { selected: { id: 'c++', label: 'C++', level: 'gold' }, grouping: 'highest', projects: [], busy: true, error: '', total: 0, hasMore: false } })
    wrappers.push(wrapper)
    expect(wrapper.text()).toContain('Opening the assessments')
    await wrapper.setProps({ busy: false })
    expect(wrapper.text()).toContain('No assessments match')
    await wrapper.setProps({ error: 'Unavailable' })
    await wrapper.get('[data-testid="language-evidence-retry"]').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
    await wrapper.setProps({ error: '', total: 2, projects: page().projects, grouping: 'cumulative', hasMore: true })
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('2 assessments; showing 1')
    expect(wrapper.text()).toContain('At least Gold')
    expect(wrapper.text()).toContain('<script>untrusted</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    await wrapper.get('[data-testid="language-evidence-more"]').trigger('click')
    expect(wrapper.emitted('more')).toHaveLength(1)
    await wrapper.setProps({ busy: true })
    expect(wrapper.get('[data-testid="language-evidence-more"]').attributes('disabled')).toBeDefined()
    const emptyProject = { ...page().projects[0]!, name: null, raw: null, annotations: [] }
    await wrapper.setProps({ busy: false, total: 1, projects: [emptyProject] })
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('1 assessment')
    expect(wrapper.text()).toContain('Project 101')
    expect(wrapper.text()).toContain('No language entry provided.')
    await wrapper.get('[data-testid="close-evidence"]').trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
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
