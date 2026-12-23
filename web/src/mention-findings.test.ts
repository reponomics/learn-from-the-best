import { FINDING_TABLE_LIMITS } from './finding-display'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { mentionCsv, mentionParts, mentionRows, useMentionFindings } from './mention-findings'
import type { MentionDetail, MentionPage, MentionProject, MentionResult } from './mention-findings-types'
import FindingSelect from './components/FindingSelect.vue'
import MentionFindings from './components/MentionFindings.vue'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('./finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

function project(id = 1, count = 100): MentionProject { return { id, name: `Project ${id}`, source_url: `https://www.bestpractices.dev/en/projects/${id}`, repo_url: 'https://example.org/repo', homepage_url: 'https://example.org', tiered_percentage: 100, highest_badge: 'Passing', name_policy: { status: 'candidate', reason: 'Bounded text, not verified identity.', aliases: ['Example'] }, counts: { responses: count, occurrences: count * 2, projects: Math.round(count / 2), self_responses: 0, external_responses: count }, rank: id } }
function summary(): MentionResult { return { snapshot: { sha256: 'source', generation: 'one', acquired_at: '2026-12-01T04:18:33Z', acquisition_started_at: '2026-12-01T04:00:00Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T10:01:02Z', projects: 14662 }, selection: { mode: 'name', scope: 'external' }, population: { projects: 14662, responses: 523293, badge_holders: 5364, matched_responses: 10000 }, projects: [project(), ...Array.from({ length: FINDING_TABLE_LIMITS.mentions }, (_, i) => project(i + 2, 90 - i))], notes: ['Recorded names are self-declared.'] } }
function detail(): MentionDetail { return { snapshot: summary().snapshot, selection: summary().selection, project: project(), comparisons: [{ mode: 'url', scope: 'all', counts: project().counts }, { mode: 'name', scope: 'external', counts: project().counts }, { mode: 'combined', scope: 'self', counts: project().counts }], sources: [{ id: 10, name: 'Citing project', responses: 20 }] } }
function page(id = 1, more = true): MentionPage {
  const text = '😀 Project 1 uses <script>literal</script>.'
  return { snapshot: summary().snapshot, selection: summary().selection, project: project(), responses: [{ id, criterion_id: 'test', criterion_label: 'Public test suite', status: 'Met', text, self: false, matches: [{ kind: 'name', start: 3, end: 12, value: 'Project 1' }], project: { id: 10, name: 'Citing project', source_url: 'https://www.bestpractices.dev/en/projects/10', repo_url: 'https://example.org/other', project_entry_attribution: 'Contributor', project_entry_license: 'CC-BY-3.0' } }], total: 40, has_more: more, next_after: id }
}
const response = (data: unknown) => ({ ok: true, json: async () => data })
let wrappers: VueWrapper[]
beforeEach(() => { wrappers = [] })
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('mention helpers', () => {
  it('sorts distinct metrics with stable ties, searches identities and exports safe names with provenance', () => {
    const data = summary(); data.projects[1]!.counts.projects = 200; data.projects[2]!.counts.responses = 100
    expect(mentionRows(data.projects, '', 'projects')[0]!.id).toBe(2)
    expect(mentionRows(data.projects, '', 'responses').slice(0, 3).map(row => row.display_rank)).toEqual([1, 1, 3])
    expect(mentionRows(data.projects, 'Project 12', 'occurrences').map(row => row.id)).toEqual([12])
    expect(mentionRows(data.projects, 'example.org', 'responses')).toHaveLength(data.projects.length)
    data.projects[0]!.name = '=FORMULA("bad")'; data.projects[0]!.repo_url = null; data.projects[0]!.homepage_url = null
    const csv = mentionCsv(data, data.projects, 'projects', 'Project')
    expect(csv).toContain('"\'=FORMULA(""bad"")"'); expect(csv).toContain('"source","one"'); expect(csv).toContain('"name","external","projects","Project"')
    expect(csv).toContain('mentioning_project_ids'); expect(csv).not.toContain('self_responses'); expect(csv).not.toContain('external_responses')
    data.projects[0]!.name = null; data.snapshot.generation = undefined
    expect(mentionCsv(data, [data.projects[0]!], 'responses', '')).toContain('"1","","Passing"')
  })
  it('highlights UTF-16 spans, merges overlaps and retains literal untrusted markup', () => {
    const row = page().responses[0]!
    expect(mentionParts(row.text, row.matches)).toEqual([{ text: '😀 ', mark: false }, { text: 'Project 1', mark: true }, { text: ' uses <script>literal</script>.', mark: false }])
    expect(mentionParts('abcde', [{ kind: 'url', start: -3, end: 3, value: '' }, { kind: 'name', start: 2, end: 20, value: '' }, { kind: 'name', start: 8, end: 10, value: '' }])).toEqual([{ text: 'abcde', mark: true }])
    expect(mentionParts('plain', [])).toEqual([{ text: 'plain', mark: false }]); expect(mentionParts('', [])).toEqual([])
  })
})

describe('mention findings view', () => {
  let data: MentionResult, comparison: MentionDetail, evidence: MentionPage, fetch: ReturnType<typeof vi.fn>
  function start() { const wrapper = mount(MentionFindings, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
  beforeEach(() => {
    data = summary(); comparison = detail(); evidence = page()
    fetch = vi.fn(async (url: string) => response(url.startsWith('/api/mention-finding-responses') ? evidence : url.startsWith('/api/mention-project') ? comparison : data)); vi.stubGlobal('fetch', fetch)
  })
  it('keeps aggregate target rankings and comparisons without citing assessments or response requests', async () => {
    features.FINDING_EVIDENCE_ENABLED = false
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="mention-table"]').text()).toContain('Project 1')
    expect(wrapper.get('[data-testid="name-warning"]').text()).not.toContain('highlighted explanations')
    await wrapper.get('[data-testid="mention-project"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).toContain('Name mentions')
    expect(wrapper.findAll('[data-testid="mention-comparison-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).not.toContain('Self only')
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).not.toContain('Including self')
    expect(wrapper.find('[data-testid="citing-projects"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="mention-evidence"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Citing project')
    expect(wrapper.find('[data-testid="answer-text"]').exists()).toBe(false)
    expect(fetch.mock.calls.map(([url]) => new URL(url, 'https://example.test').pathname)).toEqual(['/api/mention-findings', '/api/mention-project'])
  })
  it('shows other-project counts, changes matching, and groups responses by source project ID', async () => {
    data.projects[0]!.counts.projects = 1; data.projects[1]!.counts.projects = 80
    const wrapper = start(); expect(wrapper.text()).toContain('Reading the mention analysis'); await flushPromises()
    expect(fetch.mock.calls[0]![0]).toBe('/api/mention-findings?mode=name&scope=external')
    expect(wrapper.findAllComponents(FindingSelect).find(control => control.attributes('data-testid') === 'mention-mode')!.props()).toMatchObject({ modelValue: 'name' })
    expect(wrapper.find('[data-testid="mention-scope"]').exists()).toBe(false)
    expect(wrapper.findAllComponents(FindingSelect).find(control => control.attributes('data-testid') === 'mention-metric')!.props()).toMatchObject({ options: [{ value: 'responses' }, { value: 'projects' }] })
    expect(wrapper.get('[data-testid="mention-count-note"]').text()).toContain('Each response from another project counts once')
    expect(wrapper.text()).toContain('523,293 nonblank responses'); expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01:02 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:00:00 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:18:33 UTC')
    expect(wrapper.findAll('[data-testid="mention-row"]')).toHaveLength(FINDING_TABLE_LIMITS.mentions)
    await wrapper.get('[data-testid="mention-show-all"]').trigger('click'); expect(wrapper.findAll('[data-testid="mention-row"]')).toHaveLength(data.projects.length)
    await wrapper.get('[data-testid="mention-show-all"]').trigger('click')
    await wrapper.getComponent('[data-testid="mention-mode"]').setValue('url'); await flushPromises(); expect(wrapper.find('[data-testid="name-warning"]').exists()).toBe(false)
    await wrapper.getComponent('[data-testid="mention-mode"]').setValue('name'); await flushPromises(); expect(fetch.mock.calls.at(-1)![0]).toContain('mode=name'); expect(wrapper.get('[data-testid="name-warning"]').text()).toContain('Inspect the highlighted explanations')
    await wrapper.getComponent('[data-testid="mention-mode"]').setValue('combined'); await flushPromises()
    expect(fetch.mock.calls.every(([url]) => new URL(url, 'https://example.test').searchParams.get('scope') === 'external')).toBe(true)
    const requests = fetch.mock.calls.length
    await wrapper.getComponent('[data-testid="mention-metric"]').setValue('projects')
    expect(wrapper.get('[data-testid="mention-bars"] figcaption').text()).toContain('Other project IDs')
    expect(wrapper.get('[data-testid="mention-count-note"]').text()).toBe('Each other assessment ID counts once per mentioned project.')
    expect(wrapper.get('[data-testid="mention-bar-label"]').text()).toContain('Project 2')
    expect(wrapper.get('[data-testid="mention-bar-count"]').text()).toBe('80')
    expect(wrapper.get('[data-testid="mention-project"]').text()).toBe('1. Project 2')
    expect(fetch.mock.calls).toHaveLength(requests)
    await wrapper.getComponent('[data-testid="mention-metric"]').setValue('responses')
    expect(wrapper.get('[data-testid="mention-bar-label"]').text()).toContain('Project 1')
    expect(wrapper.get('[data-testid="mention-project"]').text()).toBe('1. Project 1')
    await wrapper.get('[data-testid="mention-query"]').setValue('no-match'); expect(wrapper.text()).toContain('No projects match these filters.'); expect(wrapper.find('[data-testid="mention-bars"]').exists()).toBe(false)
    await wrapper.get('[data-testid="mention-query"]').setValue('Project 1'); expect(wrapper.findAll('[data-testid="mention-row"]')).toHaveLength(data.projects.filter(project => project.name?.includes('Project 1')).length)
  })
  it('opens a bar with identity links, comparison counts and literal highlighted evidence, then restores focus', async () => {
    evidence.responses[0]!.level = 'passing'
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="mention-bar-select"]'); (trigger.element as HTMLElement).focus(); await trigger.trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('mode=name&scope=external&project=1&generation=one&after=0')
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).toContain('Name mentions'); expect(wrapper.get('[data-testid="citing-projects"]').text()).toContain('Citing project')
    expect(wrapper.findAll('[data-testid="mention-comparison-row"]')).toHaveLength(1)
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).not.toContain('URL references')
    expect(wrapper.get('[data-testid="mention-comparisons"]').text()).not.toContain('URLs or names')
    expect(wrapper.get('mark').text()).toBe('Project 1'); expect(wrapper.get('[data-testid="answer-text"]').text()).toContain('😀 Project 1 uses <script>literal</script>'); expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.get('[data-testid="match-kinds"]').text()).toContain('name candidate')
    expect(wrapper.get('[data-testid="mention-response-link"]').attributes('href')).toBe('https://www.bestpractices.dev/en/projects/10/passing#test')
    expect(wrapper.find('a[href="https://example.org/repo"]').exists()).toBe(false)
    await wrapper.get('[data-testid="close-mention"]').trigger('click'); expect(document.activeElement).toBe(trigger.element)
    await wrapper.get('[data-testid="mention-project"]').trigger('click'); await flushPromises(); expect(wrapper.find('[data-testid="mention-evidence"]').exists()).toBe(true)
  })
  it('retries failed pages without duplicates and displays missing names, URL matches and safe links', async () => {
    const wrapper = start(); await flushPromises(); await wrapper.get('[data-testid="mention-project"]').trigger('click'); await flushPromises()
    fetch.mockRejectedValueOnce(new Error('Page unavailable')); await wrapper.get('[data-testid="mention-evidence-more"]').trigger('click'); await flushPromises()
    evidence = page(2, false); evidence.responses[0]!.matches[0]!.kind = 'url'; evidence.responses[0]!.project.name = null
    await wrapper.get('[data-testid="mention-evidence-retry"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('after=1'); expect(wrapper.findAll('[data-testid="mention-evidence-entry"]')).toHaveLength(2)
    expect(wrapper.text()).toContain('URL reference'); expect(wrapper.text()).toContain('Project 10')
    await wrapper.get('[data-testid="close-mention"]').trigger('click')
    data.projects[0]!.repo_url = 'javascript:alert(1)'; data.projects[0]!.homepage_url = null; data.projects[0]!.name = null; data.projects[0]!.name_policy.aliases = []
    comparison.sources[0]!.name = null
    await wrapper.getComponent('[data-testid="mention-mode"]').setValue('url'); await flushPromises(); await wrapper.get('[data-testid="mention-project"]').trigger('click'); await flushPromises()
    expect(wrapper.findAll('[data-testid="identity-links"] a')).toHaveLength(1); expect(wrapper.get('#mention-detail-heading').text()).toContain('Project 1')
  })
  it('recovers summary and comparison errors and exports all filtered rows', async () => {
    data.projects[0]!.counts.projects = 1; data.projects[1]!.counts.projects = 80
    fetch.mockRejectedValueOnce(new Error('Analysis unavailable')); const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="mention-retry"]').trigger('click'); await flushPromises()
    fetch.mockRejectedValueOnce(new Error('Comparison unavailable')); await wrapper.get('[data-testid="mention-project"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="research-detail"] [role="alert"]').text()).toContain('Comparison unavailable')
    await wrapper.get('[data-testid="mention-detail-retry"]').trigger('click'); await flushPromises(); expect(wrapper.find('[data-testid="mention-comparisons"]').exists()).toBe(true)
    const create = vi.fn(() => 'blob:mentions'), revoke = vi.fn(); vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const contents: BlobPart[][] = []
    vi.stubGlobal('Blob', class { constructor(parts: BlobPart[]) { contents.push(parts) } })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.getComponent('[data-testid="mention-metric"]').setValue('projects')
    await wrapper.get('[data-testid="mention-export"]').trigger('click'); expect(click).toHaveBeenCalledOnce(); expect(revoke).toHaveBeenCalledWith('blob:mentions')
    const csv = String(contents[0]![0])
    expect(csv.split('\r\n')[1]).toContain('"2","Project 2"')
    expect(csv).toContain('"external","projects"')
    expect(csv).not.toContain('self_responses')
  })
})

describe('mention request lifecycle', () => {
  interface Pending { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
  let requests: Pending[]
  const flush = async () => { await flushPromises(); await nextTick() }
  async function respond(index: number, data: unknown) { requests[index]!.resolve(response(data)); await flush() }
  function start() { let state!: ReturnType<typeof useMentionFindings>; const wrapper = mount(defineComponent({ setup() { state = useMentionFindings(); return () => null } })); wrappers.push(wrapper); return state }
  beforeEach(() => { requests = []; vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => requests.push({ url, signal: options.signal, resolve, reject })))) })
  it('ignores obsolete summaries and errors and refreshes without resetting the selected mode', async () => {
    const state = start(); state.more(); state.retryEvidence(); void state.loadDetail(); expect(requests).toHaveLength(1)
    state.selection.value.mode = 'url'; await nextTick(); expect(requests[0]!.signal?.aborted).toBe(true); await respond(0, summary()); expect(state.result.value).toBeNull()
    state.selection.value.mode = 'combined'; await nextTick(); requests[1]!.reject(new Error('Old failure')); await flush(); expect(state.error.value).toBe('')
    await respond(2, summary()); void state.loadSummary(); await nextTick(); expect(requests[3]!.url).toContain('mode=combined&scope=external'); await respond(3, summary())
  })
  it('pins generationsuses changed evidence, and discards late project details', async () => {
    const state = start(); await respond(0, summary()); state.openProject(project())
    expect(requests[1]!.url).toContain('generation=one'); expect(requests[2]!.url).toContain('generation=one')
    const changed = { ...summary().snapshot, generation: 'two' }; await respond(1, { ...detail(), snapshot: changed }); await respond(2, { ...page(), snapshot: changed })
    expect(state.detailError.value).toContain('Reload the page'); expect(state.evidenceError.value).toContain('Reload the page')
    state.openProject(project()); state.openProject(project(2)); expect(requests[3]!.signal?.aborted).toBe(true)
    requests[3]!.reject(new Error('Old detail')); requests[4]!.reject(new Error('Old evidence')); await flush(); expect(state.detailError.value).toBe(''); expect(state.evidenceError.value).toBe('')
    state.closeProject(); await respond(5, detail()); await respond(6, page()); expect(state.detail.value).toBeNull(); expect(state.responses.value).toEqual([])
  })
  it('retries first pages, prevents concurrent pages, and cancels requests on disposal', async () => {
    const state = start(); await respond(0, summary()); state.openProject(project()); await respond(1, detail())
    requests[2]!.reject(new Error('First page failed')); await flush(); state.retryEvidence(); expect(requests[3]!.url).toContain('after=0'); await respond(3, page())
    state.more(); state.more(); expect(requests).toHaveLength(5); await respond(4, page(2, false)); state.more(); expect(state.responses.value.map(row => row.id)).toEqual([1, 2])
    state.openProject(project(2)); wrappers[0]!.unmount(); wrappers = []
    expect(requests[5]!.signal?.aborted).toBe(true); expect(requests[6]!.signal?.aborted).toBe(true)
    requests[5]!.reject(new Error('Disposed')); requests[6]!.reject(new Error('Disposed')); await flush(); expect(state.detailError.value).toBe(''); expect(state.evidenceError.value).toBe('')
  })
})
