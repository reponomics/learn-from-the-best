import { ElSegmented } from 'element-plus'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import RequirementExplorer from './RequirementExplorer.vue'
import FindingEvidence from './FindingEvidence.vue'
import type { FindingProjectPage, FindingsResult } from '../findings-types'
import { readSharedSearch } from '../search-sharing'
import { requirementResponseSearch } from '../finding-response-search'

const generation = 'a'.repeat(64)
function summary(): FindingsResult {
  return {
    snapshot: { sha256: 'snapshot-hash', generation, acquired_at: '2026-12-01T04:18:33Z', projects: 14662, catalog_revision: 'pinned-revision' },
    cohort: { level: 'silver', mode: 'remaining', value: 1, denominator: 144, candidates: 145, prerequisite_excluded: 1, score_mismatch_excluded: 0, criteria_count: 55 },
    ranking: [
      { criterion: 'access_continuity', description: 'The project MUST continue when a maintainer leaves.', projects: 104, percent_of_cohort: 72.22, sole_remaining: 104, reasons: { unmet_required: 100, unanswered: 4 } },
      ...Array.from({ length: 12 }, (_, i) => ({ criterion: `other_condition_${i}`, description: `<script>Untrusted ${i}</script>`, projects: 2, percent_of_cohort: 1.39, sole_remaining: 2, reasons: { unanswered: 2 } })),
      { criterion: 'no_failures', description: 'Nobody fails this.', projects: 0, percent_of_cohort: 0, sole_remaining: 0, reasons: {} },
    ],
  }
}
function evidence(): FindingProjectPage {
  return {
    projects: [
      { id: 101, name: 'Example project', repo_url: 'https://example.org/repository', percentage: 98, remaining: 1, reason: 'unmet_required', status: 'Unmet', text: 'Only one maintainer currently has access. <script>do not execute</script>', created_at: null, source_url: 'https://www.bestpractices.dev/en/projects/101' },
      { id: 102, name: null, repo_url: 'javascript:alert(1)', percentage: 96, remaining: 2, reason: 'unanswered', status: '?', text: '', created_at: null, source_url: 'https://www.bestpractices.dev/en/projects/102' },
    ], total: 104, has_more: true, next_after: 102,
  }
}
let fetch: ReturnType<typeof vi.fn>, current: FindingsResult
let wrappers: VueWrapper[]
const response = (data: unknown) => ({ ok: true, json: async () => data })
function start() { const wrapper = mount(RequirementExplorer, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
beforeEach(() => {
  wrappers = []; current = summary()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
  fetch = vi.fn(async (address: string) => {
    const url = new URL(address, 'https://example.test')
    return response({ ...current, cohort: { ...current.cohort, level: url.searchParams.get('level'), mode: url.searchParams.get('mode'), value: Number(url.searchParams.get('value')) } })
  })
  vi.stubGlobal('fetch', fetch)
})
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('remaining requirements table', () => {
  it('explores Baseline levels and wider groups with pinned requests and shareable Baseline response filters', async () => {
    current.cohort = { ...current.cohort, level: 'baseline-3', denominator: 77, criteria_count: 21 }
    current.ranking = [{ criterion: 'osps_qa_07_01', description: 'Require independent human approval before merging.',
      projects: 75, percent_of_cohort: 97.4, sole_remaining: 75, reasons: { unmet_required: 75 } }]
    const wrapper = mount(RequirementExplorer, { props: { study: 'baseline-requirements', snapshot: current.snapshot }, attachTo: document.body })
    wrappers.push(wrapper)
    await flushPromises()
    expect(fetch.mock.calls[0]![0]).toBe(`/api/baseline-findings?level=baseline-3&mode=remaining&value=1&generation=${generation}`)
    expect(wrapper.getComponent(ElSegmented).text()).toBe('Baseline 1Baseline 2Baseline 3')
    expect(wrapper.get('.table-caption').text()).toContain('before Baseline 3')
    expect(wrapper.get('[data-testid="requirement-name"] i').text()).toBe('OSPS-QA-07.01')
    await wrapper.get('[data-testid="requirement-name"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-wording"] code').text()).toBe('OSPS-QA-07.01')
    const selection = readSharedSearch(wrapper.get('[data-testid="findings-responses"]').attributes('href')!)!
    expect(selection.filters).toMatchObject({ criteria: [{ id: 'OSPS-QA-07.01' }], baseline: [295, 295], baselineLevel: ['baseline-3'], metalLevel: 'none', metal: null })
    await wrapper.get('[data-testid="findings-responses"]').trigger('click')
    expect(wrapper.emitted('responses')).toEqual([[selection]])
    await wrapper.getComponent(ElSegmented).setValue('baseline-2')
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3)
    await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toBe(`/api/baseline-findings?level=baseline-2&mode=remaining&value=3&generation=${generation}`)
    expect(wrapper.get('.table-caption').text()).toContain('before Baseline 2')
    expect(wrapper.get('[data-testid="cohort-summary"]').text()).toContain('1–3 left')
  })

  it('shows the full ranking including zero counts, with one count column for the one-left group', async () => {
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toBe('Loading the table…')
    await flushPromises()
    expect(wrapper.get('h3').text()).toBe('Explore the data')
    expect(wrapper.get('[data-testid="cohort-summary"]').text()).toBe('144 projects · 1 left · 14 criteria')
    expect(wrapper.findAll('[data-testid="findings-row"]')).toHaveLength(current.ranking.length)
    expect(wrapper.findAll('thead th')).toHaveLength(2)
    expect(wrapper.get('[data-testid="findings-sort-projects-button"]').text()).toBe('1 left↓')
    expect(wrapper.find('[data-testid="findings-sort-sole"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="findings-mode"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="findings-show-all"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="requirement-chart"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain('72.2%')
    expect(wrapper.get('[role="region"]').attributes('aria-label')).toBe('Remaining requirements table')
    expect(wrapper.get('[role="region"]').attributes('tabindex')).toBe('0')
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('sorts the full population and exposes both direction and the next action', async () => {
    const wrapper = start(); await flushPromises()
    const heading = wrapper.get('[data-testid="findings-sort-projects"]')
    const button = wrapper.get('[data-testid="findings-sort-projects-button"]')
    expect(heading.attributes('aria-sort')).toBe('descending')
    expect(button.attributes('aria-label')).toBe('Sort by 1 left, ascending')
    await button.trigger('click')
    expect(heading.attributes('aria-sort')).toBe('ascending')
    expect(button.text()).toContain('↑')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('No failures')
    await button.trigger('click')
    expect(heading.attributes('aria-sort')).toBe('descending')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('Access continuity')
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('changes badge and remaining count, distinguishing all matching projects from the one-left subset', async () => {
    current.ranking[0]!.sole_remaining = 1
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent(ElSegmented).setValue('gold'); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('level=gold&mode=remaining&value=3')
    expect(wrapper.findAll('thead th')).toHaveLength(3)
    expect(wrapper.get('[data-testid="findings-sort-projects-button"]').text()).toBe('1–3 left↓')
    expect(wrapper.get('[data-testid="findings-sort-sole-button"]').text()).toBe('1 left↕')
    expect(wrapper.text()).toContain('“1 left” is included in “1–3 left”')
    await wrapper.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-sort-sole"]').attributes('aria-sort')).toBe('descending')
    expect(wrapper.get('[data-testid="findings-sort-projects"]').attributes('aria-sort')).toBe('none')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('Other condition')
    await wrapper.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-sort-sole"]').attributes('aria-sort')).toBe('ascending')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('No failures')
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(5); await flushPromises()
    expect(wrapper.get('[data-testid="cohort-summary"]').text()).toContain('1–5 left')
  })

  it('uses exact counts for both column shares on the same selected-group scale', async () => {
    current.cohort.denominator = 269
    Object.assign(current.ranking[0]!, { projects: 193, percent_of_cohort: 71.75, sole_remaining: 104 })
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3); await flushPromises()
    const cells = wrapper.get('[data-testid="findings-row"]').findAll('td')
    expect(cells.map(cell => cell.get('.aggregate-count').text())).toEqual(['193', '104'])
    expect(cells.map(cell => cell.get('.cohort-share').text())).toEqual(['71.7%', '38.7%'])
    for (const [index, count] of [193, 104].entries()) {
      expect(Number.parseFloat((cells[index]!.get('.share-bar i').element as HTMLElement).style.width)).toBeCloseTo(count / 269 * 100, 4)
    }
    expect(wrapper.get('.table-note').text()).toContain('full group of 269 projects')
    const zeroCells = wrapper.findAll('[data-testid="findings-row"]').at(-1)!.findAll('td')
    expect(zeroCells.map(cell => cell.get('.cohort-share').text())).toEqual(['0.0%', '0.0%'])
    expect(zeroCells.every(cell => (cell.get('.share-bar i').element as HTMLElement).style.width === '0%')).toBe(true)
  })

  it('distinguishes unavailable shares from zero', async () => {
    current.ranking[0]!.percent_of_cohort = null
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(5); await flushPromises()
    const cells = wrapper.get('[data-testid="findings-row"]').findAll('td')
    expect(cells.map(cell => cell.get('.cohort-share').text())).toEqual(['—', '—'])
    expect(cells.every(cell => !cell.find('.share-bar i').exists())).toBe(true)
  })

  it('holds the previous table space through loading and failure without showing stale results', async () => {
    const wrapper = start(); await flushPromises()
    const region = wrapper.get('.explorer-results')
    vi.spyOn(region.element, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 600, 620))
    let reject!: (reason: Error) => void
    fetch.mockImplementationOnce(() => new Promise((_, rejectRequest) => { reject = rejectRequest }))
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3)
    expect(region.get('[aria-busy]').attributes('aria-busy')).toBe('true')
    expect(wrapper.get('[role="status"]').element.closest('[aria-busy="true"]')).toBeNull()
    expect((region.element as HTMLElement).style.minHeight).toBe('620px')
    expect(wrapper.find('[data-testid="findings-table"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="findings-export"]').attributes('disabled')).toBeDefined()
    reject(new Error('Findings unavailable')); await flushPromises()
    expect(region.get('[aria-busy]').attributes('aria-busy')).toBe('false')
    expect((region.element as HTMLElement).style.minHeight).toBe('620px')
    expect(wrapper.get('[role="alert"]').text()).toContain('Findings unavailable')
    await wrapper.get('[data-testid="findings-retry"]').trigger('click'); await flushPromises()
    expect((region.element as HTMLElement).style.minHeight).toBe('')
    expect(wrapper.get('[data-testid="cohort-summary"]').text()).toContain('1–3 left')
    expect(wrapper.get('[data-testid="findings-export"]').attributes('disabled')).toBeUndefined()
  })

  it('keeps the visible column sorted when returning from a wider group to exactly one', async () => {
    const wrapper = start(); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3); await flushPromises()
    await wrapper.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    await wrapper.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-sort-sole"]').attributes('aria-sort')).toBe('ascending')
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(1); await flushPromises()
    expect(wrapper.find('[data-testid="findings-sort-sole"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="findings-sort-projects"]').attributes('aria-sort')).toBe('ascending')
    expect(wrapper.get('[data-testid="findings-sort-projects-button"]').text()).toBe('1 left↑')
    expect(wrapper.get('[data-testid="findings-sort-projects-button"]').attributes('aria-label')).toBe('Sort by 1 left, descending')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('No failures')
    await wrapper.get('[data-testid="findings-sort-projects-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-sort-projects"]').attributes('aria-sort')).toBe('descending')
    expect(wrapper.get('[data-testid="requirement-name"]').text()).toContain('Access continuity')
  })

  it('expands exact wording across the whole row and links to the selected response group', async () => {
    current.ranking[0]!.rules = { requirement: 'MUST', na_allowed: false, na_justification_required: false, met_justification_required: true, met_url_required: true }
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="requirement-name"]')
    expect(trigger.attributes('aria-expanded')).toBe('false')
    await trigger.trigger('click')
    const wording = wrapper.get('[data-testid="findings-wording"]')
    expect(trigger.attributes('aria-expanded')).toBe('true')
    expect(wording.attributes('id')).toBe(trigger.attributes('aria-controls'))
    expect(wording.get('td').attributes('colspan')).toBe('2')
    expect(wording.get('p').text()).toBe(`${current.ranking[0]!.description} (URL required)`)
    expect(wording.get('[data-testid="criterion-rules"]').findAll('.el-tag').map(tag => tag.text())).toEqual(['MUST', 'URL for Met'])
    const link = wrapper.get('[data-testid="findings-responses"]')
    const expected = requirementResponseSearch(current.cohort, 'access_continuity')
    expect(readSharedSearch(link.attributes('href')!)).toEqual(expected)
    await link.trigger('click')
    expect(wrapper.emitted('responses')).toEqual([[expected]])
    expect(fetch).toHaveBeenCalledOnce()
    expect(wrapper.findComponent(FindingEvidence).exists()).toBe(false)
    await trigger.trigger('click')
    expect(wrapper.find('[data-testid="findings-wording"]').exists()).toBe(false)

    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue(3); await flushPromises()
    await wrapper.get('[data-testid="requirement-name"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-wording"] td').attributes('colspan')).toBe('3')
    await wrapper.get('[data-testid="findings-responses"]').trigger('click')
    expect(wrapper.emitted('responses')?.at(-1)).toEqual([requirementResponseSearch({ ...current.cohort, value: 3 }, 'access_continuity')])
  })

  it('escapes criterion text, skips empty groups, and links without a publication generation', async () => {
    const wrapper = start(); await flushPromises()
    const triggers = wrapper.findAll('[data-testid="requirement-name"]')
    await triggers.find(item => item.text().includes('Other condition 0'))!.trigger('click')
    expect(wrapper.get('[data-testid="findings-wording"] p').text()).toBe('<script>Untrusted 0</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    await triggers.find(item => item.text().includes('No failures'))!.trigger('click')
    expect(wrapper.get('[data-testid="findings-wording"] p').text()).toBe('Nobody fails this.')
    expect(wrapper.find('[data-testid="findings-responses"]').exists()).toBe(false)
    delete current.snapshot.generation
    await wrapper.getComponent(ElSegmented).setValue('passing'); await flushPromises()
    expect(wrapper.find('[data-testid="findings-wording"]').exists()).toBe(false)
    await wrapper.get('[data-testid="requirement-name"]').trigger('click')
    expect(readSharedSearch(wrapper.get('[data-testid="findings-responses"]').attributes('href')!)?.filters).toMatchObject({ responseGroup: null, metal: [98, 98] })
  })

  it('preserves browser navigation for modified response-link clicks', async () => {
    const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="requirement-name"]').trigger('click')
    const link = wrapper.get('[data-testid="findings-responses"]')
    for (const modifier of ['ctrlKey', 'metaKey']) {
      const event = new MouseEvent('click', { bubbles: true, cancelable: true, [modifier]: true })
      link.element.dispatchEvent(event)
      expect(event.defaultPrevented).toBe(false)
    }
    expect(wrapper.emitted('responses')).toBeUndefined()
    await link.trigger('click')
    expect(wrapper.emitted('responses')).toHaveLength(1)
  })

  it('offers a wider group when the selected group is empty', async () => {
    current = { ...current, cohort: { ...current.cohort, denominator: 0 }, ranking: [] }
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="findings-empty"]').text()).toContain('No projects in this group.')
    expect(wrapper.find('[data-testid="findings-table"]').exists()).toBe(false)
    current = { ...summary(), cohort: { ...summary().cohort, denominator: 1 } }
    await wrapper.get('[data-testid="findings-reset"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('mode=remaining&value=5')
    expect(wrapper.get('[data-testid="cohort-summary"]').text()).toContain('1 project · 1–5 left')
    expect(wrapper.find('[data-testid="findings-table"]').exists()).toBe(true)
  })

  it('does not offer the already selected widest group as empty-state recovery', async () => {
    current = { ...current, cohort: { ...current.cohort, denominator: 0 }, ranking: [] }
    const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="findings-reset"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="findings-empty"]').text()).toBe('No projects in this group.')
    expect(wrapper.find('[data-testid="findings-reset"]').exists()).toBe(false)
  })

  it('retries a failed table and exports every row with snapshot identity in the selected order', async () => {
    fetch.mockRejectedValueOnce(new Error('Findings unavailable'))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Findings unavailable')
    await wrapper.get('[data-testid="findings-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    await wrapper.get('[data-testid="findings-sort-projects-button"]').trigger('click')
    const create = vi.fn<(blob: Blob) => string>(() => 'blob:findings'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.get('[data-testid="findings-export"]').trigger('click')
    expect(click.mock.instances[0]).toHaveProperty('download', 'remaining-requirements-silver-1.csv')
    expect(revoke).toHaveBeenCalledWith('blob:findings')
    const text = await new Promise<string>(resolve => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.readAsText(create.mock.calls[0]![0]) })
    expect(text.split('\r\n')[1]).toContain('"no_failures"')
    expect(text).toContain(generation)
    expect(text.trim().split('\r\n')).toHaveLength(current.ranking.length + 1)
  })
})

describe('evidence presentation', () => {
  function startEvidence() {
    const page = evidence()
    const wrapper = mount(FindingEvidence, { props: { row: summary().ranking[0]!, level: 'silver', projects: page.projects, busy: false, error: '', total: page.total, hasMore: true, reason: '', sole: false } })
    wrappers.push(wrapper)
    return wrapper
  }
  it('includes the URL notice in evidence criterion wording when required', async () => {
    const wrapper = startEvidence()
    const selected = summary().ranking[0]!
    selected.rules = { requirement: 'MUST', na_allowed: false, na_justification_required: false, met_justification_required: true, met_url_required: true }
    await wrapper.setProps({ row: selected })
    expect(wrapper.get('.criterion-wording').text()).toBe(`${selected.description} (URL required)`)
    await wrapper.setProps({ row: { ...selected, rules: { ...selected.rules, met_url_required: false } } })
    expect(wrapper.get('.criterion-wording').text()).toBe(selected.description)
  })

  it('preserves literal response text, exact assessment links, and standalone filter events', async () => {
    const wrapper = startEvidence()
    expect(wrapper.text()).toContain('<script>do not execute</script>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.text()).toContain('Project 102')
    expect(wrapper.text()).toContain('No justification provided.')
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('104 assessments; showing 2')
    expect(wrapper.findAll('[data-testid="evidence-response-link"]').map(link => link.attributes('href'))).toEqual([
      'https://www.bestpractices.dev/en/projects/101/silver#access_continuity', 'https://www.bestpractices.dev/en/projects/102/silver#access_continuity',
    ])
    await wrapper.getComponent('[data-testid="evidence-reason"]').setValue('unanswered')
    await wrapper.getComponent('[data-testid="evidence-sole"]').setValue(true)
    expect(wrapper.emitted('filter')).toEqual([[{ reason: 'unanswered', sole: false }], [{ reason: '', sole: true }]])
    await wrapper.get('[data-testid="evidence-more"]').trigger('click')
    await wrapper.get('[data-testid="evidence-close"]').trigger('click')
    expect(wrapper.emitted('more')).toEqual([[]])
    expect(wrapper.emitted('close')).toEqual([[]])
  })
  it('shows loading, retry, empty, and singular states', async () => {
    const wrapper = startEvidence()
    await wrapper.setProps({ projects: [], busy: true, total: 0 })
    expect(wrapper.get('[role="status"]').text()).toContain('Opening the assessments')
    expect(wrapper.get('[data-testid="evidence-more"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="evidence-more"]').text()).toBe('Loading assessments…')
    await wrapper.setProps({ busy: false, error: 'Evidence unavailable' })
    await wrapper.get('[data-testid="evidence-retry"]').trigger('click')
    expect(wrapper.emitted('retry')).toEqual([[]])
    await wrapper.setProps({ error: '', hasMore: false })
    expect(wrapper.get('[data-testid="evidence-empty"]').text()).toContain('Try all reasons')
    expect(wrapper.get('[role="status"]').text()).toBe('0 assessments')
    await wrapper.setProps({ total: 1, projects: [evidence().projects[0]!] })
    expect(wrapper.get('[role="status"]').text()).toBe('1 assessment')
  })
})
