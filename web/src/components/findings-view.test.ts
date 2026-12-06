import { ElSegmented } from 'element-plus'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { FINDING_TABLE_LIMITS } from '../finding-display'
import FindingsView from './FindingsView.vue'
import FindingEvidence from './FindingEvidence.vue'
import type { FindingProjectPage, FindingsResult } from '../findings-types'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('../finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

function summary(): FindingsResult {
  return {
    snapshot: { sha256: 'snapshot-hash', acquired_at: '2026-12-01T04:18:33Z', acquisition_started_at: '2026-12-01T04:00:00Z', acquisition_completed_at: '2026-12-01T04:18:33Z', analysis_completed_at: '2026-12-03T10:01:02Z', projects: 14662, catalog_revision: 'pinned-revision' },
    cohort: { level: 'silver', mode: 'remaining', value: 1, denominator: 144, candidates: 145, prerequisite_excluded: 1, score_mismatch_excluded: 0, criteria_count: 55 },
    ranking: [
      { criterion: 'access_continuity', description: 'The project MUST continue when a maintainer leaves.', projects: 104, percent_of_cohort: 72.22, sole_remaining: 104, reasons: { unmet_required: 100, unanswered: 4 } },
      ...Array.from({ length: FINDING_TABLE_LIMITS.requirements + 1 }, (_, i) => ({ criterion: `other_condition_${i}`, description: `<script>Untrusted ${i}</script>`, projects: 2, percent_of_cohort: 1.39, sole_remaining: i ? 2 : 0, reasons: { unanswered: 2 } })),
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
let fetch: ReturnType<typeof vi.fn>, current: FindingsResult, page: FindingProjectPage
let wrappers: VueWrapper[]
const response = (data: unknown) => ({ ok: true, json: async () => data })
function start() { const wrapper = mount(FindingsView, { attachTo: document.body }); wrappers.push(wrapper); return wrapper }
beforeEach(() => {
  wrappers = []; current = summary(); page = evidence()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
  fetch = vi.fn(async (address: string) => {
    const url = new URL(address, 'https://example.test')
    if (url.pathname === '/api/finding-projects') return response(page)
    if (url.pathname === '/api/criterion') return response({ variants: [
      { level: 'silver', description: 'The project MUST continue when a maintainer leaves.', details: 'Full continuity guidance.' },
      { level: 'gold', description: 'Different Gold wording.' },
    ] })
    return response({ ...current, cohort: { ...current.cohort, level: url.searchParams.get('level'), mode: url.searchParams.get('mode'), value: Number(url.searchParams.get('value')) } })
  })
  vi.stubGlobal('fetch', fetch)
})
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('Findings view', () => {
  it('reverses either count column and keeps chart controls and ordering synchronized', async () => {
    const wrapper = start(); await flushPromises()
    const projects = wrapper.get('[data-testid="findings-sort-projects"]')
    const sole = wrapper.get('[data-testid="findings-sort-sole"]')
    const firstCriterion = () => wrapper.get('[data-testid="requirement-name"]').text()
    const chartFirst = () => wrapper.get('[data-testid="requirement-chart"] [data-testid="chart-label"]').text()
    expect(projects.attributes('aria-sort')).toBe('descending')
    await projects.get('[data-testid="findings-sort-projects-button"]').trigger('click')
    expect(projects.attributes('aria-sort')).toBe('ascending')
    expect(projects.text()).toContain('↑')
    expect(firstCriterion()).toBe('Other condition 0')
    expect(chartFirst()).toBe(firstCriterion())
    expect(wrapper.get('[data-testid="requirement-chart"] [data-testid="chart-sort-direction"]').attributes('aria-label')).toBe('Sort highest to lowest')
    await projects.get('[data-testid="findings-sort-projects-button"]').trigger('click')
    expect(projects.attributes('aria-sort')).toBe('descending')
    expect(firstCriterion()).toBe('Access continuity')
    await sole.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(sole.attributes('aria-sort')).toBe('descending')
    expect(projects.attributes('aria-sort')).toBe('none')
    await sole.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(sole.attributes('aria-sort')).toBe('ascending')
    expect(firstCriterion()).toBe('Other condition 0')
    expect(chartFirst()).toBe(firstCriterion())
    await wrapper.get('[data-testid="requirement-chart"] [data-testid="chart-sort-direction"]').trigger('click')
    expect(sole.attributes('aria-sort')).toBe('descending')
    expect(firstCriterion()).toBe('Access continuity')
    await wrapper.getComponent('[data-testid="chart-sort"]').setValue('projects')
    expect(projects.attributes('aria-sort')).toBe('descending')
    await wrapper.get('[data-testid="requirement-chart"] [data-testid="chart-sort-direction"]').trigger('click')
    expect(projects.attributes('aria-sort')).toBe('ascending')
    expect(chartFirst()).toBe(firstCriterion())
    expect(fetch).toHaveBeenCalledOnce()
  })

  it('shows criterion wording and statistical counts without assessment drill-downs when evidence is disabled', async () => {
    features.FINDING_EVIDENCE_ENABLED = false
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain(current.ranking[0]!.projects.toLocaleString())
    expect(wrapper.find('[data-testid="findings-inspect-projects"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="findings-inspect-sole"]').exists()).toBe(false)
    expect(wrapper.findComponent(FindingEvidence).exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Select a count to inspect')
    await wrapper.get('[data-testid="findings-wording"] [data-testid="disclosure-toggle"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('Full continuity guidance.')
    expect(fetch.mock.calls.map(([url]) => new URL(url, 'https://example.test').pathname)).toEqual(['/api/findings', '/api/criterion'])
  })

  it('introduces a dated cohort, ranks counts, and shows provenance', async () => {
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toContain('Reading the analysis')
    await flushPromises()
    expect(wrapper.get('[data-testid="data-provenance"]').text()).toContain('3 Dec 2026, 10:01 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:00:00 UTC'); expect(wrapper.text()).toContain('1 Dec 2026, 04:18:33 UTC')
    expect(wrapper.text()).toContain('144 projects with exactly one condition remaining')
    expect(wrapper.findAll('[data-testid="findings-row"]')).toHaveLength(FINDING_TABLE_LIMITS.requirements)
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain('Access continuity')
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain('72.2%')
    expect(wrapper.find('[data-testid="findings-method"]').text()).not.toContain('snapshot-hash')
    expect(wrapper.find('[data-testid="findings-method"]').text()).not.toContain('pinned-revision')
    expect(wrapper.findAll('script')).toHaveLength(0)
    expect(wrapper.find('[data-testid="findings-wording"]').text()).toContain('Read criterion')
    expect(fetch.mock.calls.some(([url]) => url.startsWith('/api/criterion'))).toBe(false)
    await wrapper.get('[data-testid="findings-wording"] [data-testid="disclosure-toggle"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="findings-wording"]').text()).toContain('The project MUST continue')
    expect(wrapper.find('[data-testid="findings-wording"]').text()).toContain('Full continuity guidance.')
    expect(wrapper.find('[data-testid="findings-wording"]').text()).not.toContain('Different Gold wording.')
    expect(wrapper.text()).not.toContain('Nobody fails this')
    const all = wrapper.get('[data-testid="findings-show-all"]')
    await all.trigger('click')
    expect(wrapper.findAll('[data-testid="findings-row"]')).toHaveLength(current.ranking.filter(row => row.projects > 0).length)
    await all.trigger('click')
    expect(wrapper.findAll('[data-testid="findings-row"]')).toHaveLength(FINDING_TABLE_LIMITS.requirements)
  })

  it('changes badge, cohort mode and band and can sort by sole remaining', async () => {
    current.ranking[0]!.sole_remaining = 0
    const wrapper = start(); await flushPromises()
    await wrapper.get('[data-testid="findings-sort-sole-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-sort-sole"]').attributes('aria-sort')).toBe('descending')
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain('Other condition')
    await wrapper.get('[data-testid="findings-sort-projects-button"]').trigger('click')
    expect(wrapper.get('[data-testid="findings-row"]').text()).toContain('Access continuity')
    await wrapper.getComponent(ElSegmented).setValue('gold')
    await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('level=gold')
    await wrapper.getComponent('[data-testid="findings-mode"]').setValue('percentage'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('mode=percentage&value=95')
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue('90'); await flushPromises()
    expect(wrapper.text()).toContain('90–99% complete')
    await wrapper.getComponent('[data-testid="findings-mode"]').setValue('remaining'); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue('5'); await flushPromises()
    expect(wrapper.text()).toContain('one to 5 conditions remaining')
  })

  it('opens exact evidence, filters reasons and sole cases, loads more, and restores keyboard focus', async () => {
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
    const wrapper = start(); await flushPromises()
    const trigger = wrapper.get('[data-testid="findings-inspect-projects"]')
    ;(trigger.element as HTMLElement).focus()
    await trigger.trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="finding-evidence"]').text()).toContain('Example project')
    expect(wrapper.get('[data-testid="finding-evidence"]').text()).toContain('Recorded answer: Unmet')
    expect(wrapper.get('[data-testid="finding-evidence"]').text()).toContain('Project 102')
    expect(wrapper.get('[data-testid="finding-evidence"]').text()).toContain('No justification provided.')
    expect(wrapper.findAll('[data-testid="finding-evidence"] script')).toHaveLength(0)
    expect(wrapper.findAll('[data-testid="evidence-response-link"]').map(link => link.attributes('href'))).toEqual([
      'https://www.bestpractices.dev/en/projects/101/silver#access_continuity',
      'https://www.bestpractices.dev/en/projects/102/silver#access_continuity',
    ])
    expect(wrapper.get('[data-testid="evidence-text"]').text()).toContain('<script>do not execute</script>')
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toContain(`${page.total} assessments; showing ${page.projects.length}`)
    await wrapper.getComponent('[data-testid="evidence-reason"]').setValue('unanswered'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('reason=unanswered')
    await wrapper.getComponent('[data-testid="evidence-sole"]').setValue(true); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('sole=1')
    const initialProjects = page.projects.length
    page = { projects: [{ ...page.projects[0]!, id: 200 }], total: 3, has_more: false, next_after: 200 }
    await wrapper.get('[data-testid="evidence-more"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('after=102')
    expect(wrapper.findAll('[data-testid="evidence-entry"]')).toHaveLength(initialProjects + page.projects.length)
    await wrapper.get('[data-testid="evidence-close"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[data-testid="finding-evidence"]').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
    await wrapper.get('[data-testid="findings-inspect-sole"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).toContain('sole=1')
    await wrapper.get('[data-testid="requirement-name"]').trigger('click'); await flushPromises()
    expect(fetch.mock.calls.at(-1)![0]).not.toContain('sole=1')
  })

  it('explains the empty Gold percentage band and provides a useful reset', async () => {
    current = { ...current, cohort: { ...current.cohort, denominator: 0, criteria_count: 23 }, ranking: [] }
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[data-testid="findings-empty"]').text()).toContain('Try allowing more remaining conditions')
    await wrapper.getComponent(ElSegmented).setValue('gold'); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-mode"]').setValue('percentage'); await flushPromises()
    await wrapper.getComponent('[data-testid="findings-threshold"]').setValue('98'); await flushPromises()
    expect(wrapper.get('[data-testid="findings-empty"]').text()).toContain('One remaining condition gives a score of 96%')
    expect(wrapper.find('[data-testid="findings-table"]').exists()).toBe(false)
    current = { ...summary(), cohort: { ...summary().cohort, denominator: 1 } }
    await wrapper.get('[data-testid="findings-reset"]').trigger('click'); await flushPromises()
    expect(wrapper.text()).toContain('1 project with exactly one condition remaining')
    expect(wrapper.find('[data-testid="findings-table"]').exists()).toBe(true)
  })

  it('offers a retry when the analysis fails, and downloads a snapshot-tagged CSV', async () => {
    fetch.mockRejectedValueOnce(new Error('Findings unavailable'))
    const wrapper = start(); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Findings unavailable')
    await wrapper.get('[data-testid="findings-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    const create = vi.fn(() => 'blob:findings'), revoke = vi.fn()
    vi.stubGlobal('URL', class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await wrapper.get('[data-testid="findings-export"]').trigger('click')
    expect(create).toHaveBeenCalledOnce()
    expect(click).toHaveBeenCalledOnce()
    expect(revoke).toHaveBeenCalledWith('blob:findings')
  })

  it('retries evidence and describes an empty refinement', async () => {
    const wrapper = start(); await flushPromises()
    fetch.mockRejectedValueOnce(new Error('Evidence unavailable'))
    await wrapper.get('[data-testid="requirement-name"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="finding-evidence"] [role="alert"]').text()).toContain('Evidence unavailable')
    page = { projects: [], total: 0, has_more: false, next_after: 0 }
    await wrapper.get('[data-testid="evidence-retry"]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-testid="evidence-empty"]').text()).toContain('Try all reasons')
    expect(wrapper.get('[data-testid="evidence-status"]').text()).toBe('0 assessments')
  })
})

describe('evidence presentation', () => {
  it('shows loading and singular count states without unsafe links', async () => {
    const wrapper = mount(FindingEvidence, { props: { row: summary().ranking[0]!, level: 'silver', projects: [], busy: true, error: '', total: 0, hasMore: false, reason: '', sole: false } })
    wrappers.push(wrapper)
    expect(wrapper.text()).toContain('Opening the assessments')
    await wrapper.setProps({ busy: false, total: 1, projects: [evidence().projects[0]!] })
    expect(wrapper.get('[role="status"]').text()).toBe('1 assessment')
    await wrapper.setProps({ busy: true, hasMore: true })
    expect(wrapper.get('[data-testid="evidence-more"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="evidence-more"]').text()).toBe('Loading assessments…')
  })
})
