import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { RESPONSE_EXCERPT_LENGTH, RESPONSE_MATCH_CONTEXT } from '../response-display'
import type { Answer } from '../types'
import ResponseCard from './ResponseCard.vue'
import ProjectCard from './ProjectCard.vue'
import CriterionDetails from './CriterionDetails.vue'
import HighlightedText from './HighlightedText.vue'
import AssessmentLink from './AssessmentLink.vue'

const row: Answer = {
  project_id: 234, project_name: 'VLC', repo_url: 'https://example.org/vlc',
  criterion: 'build_reproducible', status: 'Unmet', text: 'The response mentions timestamps.',
  track: 'metal', track_label: 'Metal', level: 'gold', level_label: 'Gold', category: 'Builds',
}
const projectId = row.project_id
afterEach(() => vi.unstubAllGlobals())

describe('upstream assessment links', () => {
  it.each([
    ['passing', 'license', 'passing#license'],
    ['silver', 'access_continuity', 'silver#access_continuity'],
    ['gold', 'build_reproducible', 'gold#build_reproducible'],
    ['baseline-1', 'osps_ac_01_01', 'baseline-1#osps_ac_01_01'],
    ['baseline-2', 'OSPS-AC-02.01', 'baseline-2#osps_ac_02_01'],
    ['baseline-3', 'osps_ac_03_03', 'baseline-3#osps_ac_03_03'],
  ])('links %s responses to their section and canonical anchor', (level, criterion, destination) => {
    const wrapper = mount(AssessmentLink, { props: { projectId, level, criterion } })
    expect(wrapper.get('a').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}/${destination}`)
  })

  it('falls back to the assessment for unknown sections and describes the capture caveat without visible text', async () => {
    const wrapper = mount(AssessmentLink, { props: { projectId, level: 'unknown', criterion: 'retired' }, slots: { default: 'View assessment ↗' } })
    expect(wrapper.get('a').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}`)
    expect(wrapper.get('a').attributes('title')).toBeUndefined()
    expect(wrapper.get('a').attributes('aria-description')).toBe('Data may have changed since capture. Opens in a new tab.')
    expect(wrapper.text()).toBe('View assessment ↗')
    expect(wrapper.get('a').attributes('target')).toBe('_blank')
    await wrapper.setProps({ level: undefined })
    expect(wrapper.get('a').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}`)
    await wrapper.setProps({ level: 'silver', criterion: undefined })
    expect(wrapper.get('a').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}/silver`)
  })

  it.each(['mouseenter', 'focus'])('shows a tooltip on %s and dismisses it with Escape', async trigger => {
    vi.useFakeTimers()
    const wrapper = mount(AssessmentLink, { props: { projectId }, attachTo: document.body, global: { stubs: { transition: false } } })
    try {
      const link = wrapper.get('a')
      await link.trigger(trigger)
      await vi.advanceTimersByTimeAsync(150); await flushPromises()
      const tooltip = document.querySelector('[role="tooltip"]')
      expect(tooltip?.textContent).toContain('Data may have changed since capture.')
      expect(link.attributes('aria-describedby')).toBe(tooltip?.id)
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', code: 'ArrowRight', bubbles: true }))
      await vi.advanceTimersByTimeAsync(250); await flushPromises()
      expect(document.querySelector('[role="tooltip"]')).toBe(tooltip)
      expect(link.attributes('aria-describedby')).toBe(tooltip?.id)
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }))
      await vi.advanceTimersByTimeAsync(250); await flushPromises()
      expect(document.querySelector('[role="tooltip"]')).toBeNull()
      expect(link.attributes('aria-description')).toContain('Data may have changed since capture.')
    } finally { wrapper.unmount(); vi.useRealTimers() }
  })
})

describe('response excerpts', () => {
  it('highlights a literal ASCII match and escapes markup', () => {
    const wrapper = mount(HighlightedText, { props: { text: '<script>alert(1)</script> TIMESTAMP', query: 'timestamp' } })
    expect(wrapper.find('mark').text()).toBe('TIMESTAMP')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.text()).toContain('<script>')
  })

  it('centers long excerpts around the match and expands to all text', async () => {
    const text = 'x'.repeat(RESPONSE_EXCERPT_LENGTH + RESPONSE_MATCH_CONTEXT) + 'needle' + 'y'.repeat(RESPONSE_EXCERPT_LENGTH)
    const wrapper = mount(HighlightedText, { props: { text, query: 'needle' } })
    expect(wrapper.find('mark').text()).toBe('needle')
    expect(wrapper.get('[data-testid="response-text"]').text().startsWith('…')).toBe(true)
    expect(wrapper.get('[data-testid="response-text"]').text().endsWith('…')).toBe(true)
    await wrapper.setProps({ expanded: true })
    expect(wrapper.get('[data-testid="response-text"]').text()).toBe(text)
  })

  it('avoids potentially incorrect highlighting offsets for Unicode', () => {
    const wrapper = mount(HighlightedText, { props: { text: 'Straße STRASSE', query: 'strasse' } })
    expect(wrapper.find('mark').exists()).toBe(false)
    expect(wrapper.text()).toBe('Straße STRASSE')
  })
})

describe('response actions', () => {
  it('filters directly by project and criterion', async () => {
    const wrapper = mount(ResponseCard, { props: { row } })
    await wrapper.get('[data-testid="response-filter-project"]').trigger('click')
    await wrapper.get('[data-testid="response-filter-criterion"]').trigger('click')
    expect(wrapper.emitted('project')?.[0]).toEqual([{ id: projectId, name: 'VLC', repo_url: row.repo_url }])
    expect(wrapper.emitted('criterion')?.[0]).toEqual([{ id: 'build_reproducible', track: 'metal', level: 'gold' }])
    expect(wrapper.find('[data-testid="response-add-condition"]').exists()).toBe(false)
  })

  it('prints the project ID rather than the response ID', () => {
    const wrapper = mount(ResponseCard, { props: { row: { ...row, id: 99999 } } })
    expect(wrapper.get('[data-testid="response-project-id"]').text()).toContain(String(row.project_id))
  })

  it('expands and collapses long responses without changing the source text', async () => {
    const text = 'x'.repeat(RESPONSE_EXCERPT_LENGTH * 2)
    const wrapper = mount(ResponseCard, { props: { row: { ...row, text } } })
    const button = wrapper.get('[data-testid="response-expand"]')
    await button.trigger('click')
    expect(button.text()).toBe('Show less')
    expect(wrapper.get('[data-testid="response-text"]').text()).toBe(text)
    await button.trigger('click')
    expect(button.text()).toBe('Read full response')
    expect(wrapper.get('[data-testid="response-text"]').text().length).toBeLessThan(text.length)
  })

  it.each(['click', 'Enter', ' '])('expands an elided response body using %s', async action => {
    // Even a short response can omit its beginning around a late search match.
    const text = 'x'.repeat(RESPONSE_MATCH_CONTEXT * 2) + 'needle'
    const wrapper = mount(ResponseCard, { props: { row: { ...row, text }, query: 'needle' } })
    const body = wrapper.get('[data-testid="response-text"]')
    expect(body.text().startsWith('…')).toBe(true)
    expect(body.attributes('role')).toBe('button')
    expect(wrapper.get('[data-testid="response-expand"]').text()).toBe('Read full response')
    if (action === 'click') await body.get('mark').trigger('click')
    else await body.trigger('keydown', { key: action })
    expect(body.text()).toBe(text)
    expect(body.attributes('role')).toBeUndefined()
    await body.trigger('click')
    expect(body.text()).toBe(text)
    await wrapper.get('[data-testid="response-expand"]').trigger('click')
    expect(body.text().startsWith('…')).toBe(true)
    wrapper.unmount()
  })

  it('allows selecting truncated text without expanding and leaves complete responses inert', async () => {
    const selection = vi.spyOn(window, 'getSelection').mockReturnValue({ isCollapsed: false } as Selection)
    const wrapper = mount(ResponseCard, { props: { row: { ...row, text: 'x'.repeat(RESPONSE_EXCERPT_LENGTH * 2) } } })
    await wrapper.get('[data-testid="response-text"]').trigger('click')
    expect(wrapper.get('[data-testid="response-expand"]').attributes('aria-expanded')).toBe('false')
    selection.mockRestore()
    await wrapper.setProps({ row })
    expect(wrapper.get('[data-testid="response-text"]').attributes('role')).toBeUndefined()
    expect(wrapper.find('[data-testid="response-expand"]').exists()).toBe(false)
    await wrapper.get('[data-testid="response-text"]').trigger('click')
    expect(wrapper.get('[data-testid="response-text"]').text()).toBe(row.text)
    wrapper.unmount()
  })

  it('links empty baseline answers to the assessment criterion regardless of the reported repository', () => {
    const wrapper = mount(ResponseCard, { props: { row: { ...row, text: '', status: null, repo_url: 'javascript:alert(1)', project_name: null, track: 'baseline', level: 'baseline-2', criterion: 'osps_ac_02_01' } } })
    expect(wrapper.get('[data-testid="response-project-source"]').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}`)
    expect(wrapper.get('[data-testid="response-source"]').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}/baseline-2#osps_ac_02_01`)
    expect(wrapper.text()).toContain('No justification provided.')
    expect(wrapper.text()).toContain('No status')
    expect(wrapper.text()).toContain('Project 234')
  })

  it('links metal responses to their criterion and prefers the decoded status label', () => {
    const wrapper = mount(ResponseCard, { props: { row: { ...row, status: 3, status_label: 'Met', repo_url: 'not a url' } } })
    expect(wrapper.get('[data-testid="response-source"]').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}/gold#build_reproducible`)
    expect(wrapper.get('[data-testid="response-status"]').text()).toBe('Met')
  })
})

async function openCriterion(wrapper: ReturnType<typeof mount>) {
  const details = wrapper.get('[data-testid="criterion-details"]')
  ;(details.element as HTMLDetailsElement).open = true
  await details.trigger('toggle')
  await flushPromises()
}

describe('criterion details', () => {
  it.each(['resolve', 'reject'])('ignores an aborted criterion request that later %ss', async outcome => {
    let resolveFirst!: (value: unknown) => void
    let rejectFirst!: (reason: Error) => void
    const first = new Promise((resolve, reject) => { resolveFirst = resolve; rejectFirst = reject })
    const fetch = vi.fn().mockReturnValueOnce(first).mockResolvedValue({
      ok: true, json: async () => ({ variants: [{ level: 'gold', description: 'Current criterion' }] }),
    })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(CriterionDetails, { props: { criterion: 'first' } })
    await openCriterion(wrapper)
    expect(wrapper.get('[role="status"]').text()).toContain('Loading')
    const firstSignal = (fetch.mock.calls[0]![1] as RequestInit).signal!
    await wrapper.setProps({ criterion: 'second' })
    await flushPromises()
    expect(firstSignal.aborted).toBe(true)
    if (outcome === 'resolve') resolveFirst({ ok: true, json: async () => ({ variants: [{ level: 'gold', description: 'Obsolete criterion' }] }) })
    else rejectFirst(new Error('Late failure'))
    await flushPromises()
    expect(wrapper.text()).toContain('Current criterion')
    expect(wrapper.text()).not.toContain('Obsolete criterion')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('defers a changed criterion request while collapsed and ignores duplicate opening events', async () => {
    let resolveRequest!: (value: unknown) => void
    const fetch = vi.fn().mockImplementation(() => new Promise(resolve => { resolveRequest = resolve }))
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(CriterionDetails, { props: { criterion: 'first' } })
    await wrapper.setProps({ criterion: 'second' })
    expect(fetch).not.toHaveBeenCalled()
    await openCriterion(wrapper)
    await openCriterion(wrapper)
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0]?.[0]).toBe('/api/criterion?id=second')
    resolveRequest({ ok: true, json: async () => ({ variants: [{ level: 'passing', description: 'Second criterion' }] }) })
    await flushPromises()
    const details = wrapper.get('[data-testid="criterion-details"]')
    ;(details.element as HTMLDetailsElement).open = false
    await details.trigger('toggle')
    expect(fetch).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('loads wording on expansion once and escapes source markup', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [{ level: 'gold', description: '<b>Criterion</b>', details: 'Details' }] }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(CriterionDetails, { props: { criterion: 'build_reproducible' } })
    expect(fetch).not.toHaveBeenCalled()
    await openCriterion(wrapper)
    expect(fetch.mock.calls[0]?.[0]).toBe('/api/criterion?id=build_reproducible')
    expect(wrapper.text()).toContain('<b>Criterion</b>')
    expect(wrapper.find('b').exists()).toBe(false)
    await wrapper.get('[data-testid="criterion-details"]').trigger('toggle')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('animates opening, closing, and cached reopening without another fetch', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [{ level: 'gold', description: 'Criterion' }] }) })
    vi.stubGlobal('fetch', fetch)
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
    const wrapper = mount(CriterionDetails, { props: { criterion: 'build_reproducible' } })
    const element = wrapper.get('[data-testid="criterion-details"]').element as HTMLDetailsElement
    const motions: { onfinish: (() => void) | null; cancel: ReturnType<typeof vi.fn> }[] = []
    element.animate = vi.fn(() => {
      const motion = { onfinish: null, cancel: vi.fn() }
      motions.push(motion)
      return motion as unknown as Animation
    })
    const summary = wrapper.get('[data-testid="disclosure-toggle"]')
    await summary.trigger('click')
    await flushPromises()
    expect(element.open).toBe(true)
    expect(motions.length).toBeGreaterThan(0)
    motions.at(-1)!.onfinish!()
    const beforeClose = motions.length
    await summary.trigger('click')
    expect(motions.length).toBeGreaterThan(beforeClose)
    expect(element.open).toBe(true)
    motions.at(-1)!.onfinish!()
    expect(element.open).toBe(false)
    const beforeReopen = motions.length
    await summary.trigger('click')
    expect(motions.length).toBeGreaterThan(beforeReopen)
    motions.at(-1)!.onfinish!()
    expect(element.open).toBe(true)
    expect(element.style.overflow).toBe('')
    expect(fetch).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('reverses an unfinished motion and cancels animation on unmount', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [] }) }))
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
    const wrapper = mount(CriterionDetails, { props: { criterion: 'first' } })
    const element = wrapper.get('[data-testid="criterion-details"]').element as HTMLDetailsElement
    const motions: { onfinish: (() => void) | null; cancel: ReturnType<typeof vi.fn> }[] = []
    element.animate = vi.fn(() => {
      const motion = { onfinish: null, cancel: vi.fn() }
      motions.push(motion)
      return motion as unknown as Animation
    })
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    await flushPromises()
    const opening = motions.at(-1)!
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    expect(opening.cancel).toHaveBeenCalled()
    expect(opening.onfinish).toBeNull()
    const closing = motions.at(-1)!
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    expect(closing.cancel).toHaveBeenCalled()
    const reopened = motions.at(-1)!
    reopened.onfinish!()
    expect(element.open).toBe(true)
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    const finalMotion = motions.at(-1)!
    wrapper.unmount()
    expect(finalMotion.cancel).toHaveBeenCalled()
    expect(finalMotion.onfinish).toBeNull()
  })

  it('opens and closes immediately when reduced motion is requested', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [] }) }))
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
    const wrapper = mount(CriterionDetails, { props: { criterion: 'first' } })
    const element = wrapper.get('[data-testid="criterion-details"]').element as HTMLDetailsElement
    element.animate = vi.fn()
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    await flushPromises()
    expect(element.open).toBe(true)
    await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
    expect(element.open).toBe(false)
    expect(element.animate).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('retries errors and explains unavailable retired wording', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: false })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(CriterionDetails, { props: { criterion: 'retired' } })
    await openCriterion(wrapper)
    expect(wrapper.get('[role="alert"]').text()).toContain('Could not load')
    fetch.mockResolvedValue({ ok: true, json: async () => ({ variants: [] }) })
    await wrapper.get('[data-testid="criterion-retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('may have been retired')
  })

  it('reloads a changed criterion while open', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [] }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(CriterionDetails, { props: { criterion: 'first' } })
    await openCriterion(wrapper)
    await wrapper.setProps({ criterion: 'second' })
    await flushPromises()
    expect(fetch.mock.calls[1]?.[0]).toBe('/api/criterion?id=second')
    wrapper.unmount()
  })

})

describe('project results', () => {
  it('renders multiple conditions and evidence without optional text or repository metadata', () => {
    const project = { id: projectId, name: 'VLC', evidence: [row, { ...row, criterion: 'test', text: 'Tests pass.' }] }
    const wrapper = mount(ProjectCard, { props: { project, conditions: [{ criterion: row.criterion }, { criterion: 'test' }] } })
    expect(wrapper.text()).toContain('Matches 2 conditions')
    expect(wrapper.findAllComponents(ResponseCard)).toHaveLength(project.evidence.length)
    expect(wrapper.find('mark').exists()).toBe(false)
    expect(wrapper.findAllComponents(AssessmentLink).every(link => link.get('a').attributes('href')?.startsWith('https://www.bestpractices.dev/'))).toBe(true)
    expect(wrapper.text()).toContain('Tests pass.')
    wrapper.unmount()
  })

  it('renders condition evidence and forwards its actions', async () => {
    const project = { id: projectId, name: 'VLC', repo_url: row.repo_url, evidence: [row] }
    const wrapper = mount(ProjectCard, { props: { project, conditions: [{ criterion: row.criterion, text: 'timestamps' }] } })
    expect(wrapper.text()).toContain('Matches 1 condition')
    expect(wrapper.get('mark').text()).toBe('timestamps')
    await wrapper.get('[data-testid="project-browse"]').trigger('click')
    expect(wrapper.emitted('project')?.[0]).toEqual([project])
    const response = wrapper.getComponent(ResponseCard)
    response.vm.$emit('project', project)
    response.vm.$emit('criterion', { id: row.criterion })
    expect(wrapper.emitted('project')).toHaveLength(2)
    expect(wrapper.emitted('criterion')?.[0]).toEqual([{ id: row.criterion }])
  })

  it('handles projects without evidence or a name', () => {
    const wrapper = mount(ProjectCard, { props: { project: { id: 1, name: null }, conditions: [] } })
    expect(wrapper.text()).toContain('Project 1')
    expect(wrapper.findComponent(ResponseCard).exists()).toBe(false)
    expect(wrapper.get('[data-testid="project-source"]').attributes('href')).toBe('https://www.bestpractices.dev/en/projects/1')
  })

  it('offers the assessment instead of the reported repository without evidence', () => {
    const wrapper = mount(ProjectCard, { props: { project: { id: projectId, name: 'VLC', repo_url: 'https://example.org/vlc' }, conditions: [] } })
    expect(wrapper.get('[data-testid="project-source"]').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}`)
  })

  it('does not expose unsafe project repository links', () => {
    const wrapper = mount(ProjectCard, { props: { project: { id: projectId, name: 'VLC', repo_url: 'javascript:alert(1)' }, conditions: [] } })
    expect(wrapper.get('[data-testid="project-source"]').attributes('href')).toBe(`https://www.bestpractices.dev/en/projects/${projectId}`)
    expect(wrapper.find('a[href^="javascript:"]').exists()).toBe(false)
  })
})
