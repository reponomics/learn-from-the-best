import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import type { FindingLevel, FindingRow, FindingsResult } from '../findings-types'
import { type RequirementStory, useRequirementStory } from '../requirement-story'
import { responseGroupFromHash, type ResponseGroup } from '../response-selection'
import FindingsView from './FindingsView.vue'

vi.mock('../requirement-story', async importOriginal => ({
  ...await importOriginal<typeof import('../requirement-story')>(), useRequirementStory: vi.fn(),
}))
const generation = 'a'.repeat(64)
function row(criterion: string, projects: number): FindingRow {
  return { criterion, projects, sole_remaining: projects, percent_of_cohort: null, description: `Exact wording for ${criterion}.`, reasons: { unmet_required: projects } }
}
function cohort(level: FindingLevel, denominator: number, ranking: FindingRow[], value = 1): FindingsResult {
  return {
    snapshot: { sha256: 'snapshot', generation, acquired_at: '2026-12-01T00:00:00Z', projects: 14662, catalog_revision: 'catalog' },
    cohort: { level, mode: 'remaining', value, denominator, candidates: denominator, prerequisite_excluded: 0, score_mismatch_excluded: 0, criteria_count: 55 }, ranking,
  }
}
function fixture(): RequirementStory {
  const silver = cohort('silver', 144, [row('access_continuity', 104), row('test_statement_coverage80', 10), row('assurance_case', 8), row('bus_factor', 5)])
  return {
    silver,
    wider: [silver, cohort('silver', 269, [row('access_continuity', 193)], 3), cohort('silver', 335, [row('access_continuity', 243)], 5)],
    levels: [cohort('passing', 193, [row('maintained', 13), row('tests_are_added', 13), row('release_notes', 11)]), silver,
      cohort('gold', 19, [row('hardened_site', 10), row('contributors_unassociated', 4), row('test_statement_coverage90', 3)])],
  }
}
let wrappers: VueWrapper[]
let state: ReturnType<typeof useRequirementStory>
let explorerMounts: number
const ExplorerStub = defineComponent({
  props: ['snapshot'], emits: ['responses'],
  setup() { explorerMounts++; return { query: ref('') } },
  template: '<label>Explorer selection<input aria-label="Explorer selection" v-model="query"></label>',
})
function start() {
  const wrapper = mount(FindingsView, { attachTo: document.body, global: { stubs: { RequirementExplorer: ExplorerStub, DataProvenance: true } } })
  wrappers.push(wrapper)
  return wrapper
}
beforeEach(() => {
  wrappers = []; explorerMounts = 0
  state = { story: ref(fixture()), busy: ref(false), error: ref(''), load: vi.fn(async () => undefined) }
  vi.mocked(useRequirementStory).mockReturnValue(state)
})
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); vi.clearAllMocks() })

describe('requirements finding', () => {
  it('presents badge comparison, continuity, wider groups, and the table in that order without a narrative preamble', () => {
    const wrapper = start()
    expect(wrapper.get('h2').text()).toBe('The last hurdle')
    expect(wrapper.get('.story-deck').text()).toBe('When a project has just one requirement left before its next badge, what is it?')
    const sections = [...wrapper.element.children].filter(child => child.tagName === 'SECTION')
    expect(sections.map(section => section.getAttribute('aria-labelledby') || section.getAttribute('aria-label'))).toEqual([
      'badges-title', 'continuity-title', 'wider-title', 'Explore the data',
    ])
    expect(wrapper.find('.comparison-reading').exists()).toBe(false)
    expect(wrapper.find('.opening-takeaway').exists()).toBe(false)
    expect(wrapper.find('[data-testid="reason-figure"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="story-method"]').exists()).toBe(false)
    expect(wrapper.get('[aria-labelledby="badges-title"] header').text()).toBe('One criterion from a badgeMost common remaining criteria')
    expect(wrapper.get('[aria-labelledby="badges-title"] header').element.nextElementSibling).toBe(wrapper.get('[data-testid="badge-comparison"]').element)
    expect(explorerMounts).toBe(1)
    expect(wrapper.getComponent(ExplorerStub).props('snapshot')).toEqual(state.story.value!.silver.snapshot)
    expect(wrapper.find('details').exists()).toBe(false)
  })

  it('prints the criterion verbatim and represents the exact counts in the square and wider-group figures', () => {
    state.story.value!.silver.ranking[0]!.description = 'The project MUST remain usable. <script>Text, not markup.</script>'
    const wrapper = start()
    expect(wrapper.get('.study-takeaway strong').text()).toBe('104 of 144')
    expect(wrapper.get('.study-takeaway').text()).toBe('104 of 144 projects one criterion from Silver have access continuity left.')
    expect(wrapper.get('blockquote').text()).toBe(state.story.value!.silver.ranking[0]!.description)
    expect(wrapper.find('script').exists()).toBe(false)
    const figure = wrapper.get('[data-testid="continuity-figure"]')
    expect(figure.get('.figure-stat').text()).toBe('72.2%')
    expect(figure.findAll('rect')).toHaveLength(144)
    expect(figure.findAll('rect.continuity-unit')).toHaveLength(104)
    expect(figure.get('svg').attributes('aria-hidden')).toBe('true')
    expect(figure.get('figcaption').text()).toContain('40 another requirement')
    const wider = wrapper.get('[data-testid="threshold-figure"]')
    expect(wider.findAll('.share-label').map(item => item.text())).toEqual(['1 criterion left', '1–3 criteria left', '1–5 criteria left'])
    expect(wider.findAll('.share-value').map(item => item.text())).toEqual(['72.2%', '71.7%', '72.5%'])
    expect(wider.findAll('.share-count').map(item => item.text())).toEqual(['104 of 144', '193 of 269', '243 of 335'])
  })

  it('updates counts when ranks and shares change without asserting a stable pattern or a leader', async () => {
    const wrapper = start()
    state.story.value!.silver.ranking[0] = row('access_continuity', 10)
    state.story.value!.silver.ranking[1] = row('test_statement_coverage80', 20)
    state.story.value!.wider[2]!.ranking[0] = row('access_continuity', 100)
    await nextTick()
    expect(wrapper.get('.opening-copy p').text()).toContain('10 of 144 projects')
    expect(wrapper.get('.figure-stat').text()).toBe('6.9%')
    expect(wrapper.findAll('rect.continuity-unit')).toHaveLength(10)
    expect(wrapper.get('[data-testid="threshold-figure"]').text()).toContain('29.9%')
    const silver = wrapper.get('[data-testid="badge-comparison"]').findAll('figure')[1]!
    expect(silver.get('.share-label').text()).toBe('Statement coverage of 80%')
    expect(wrapper.text()).not.toMatch(/barely changes|most common final|shares the top spot|more than half/)
  })

  it('includes ties at the comparison cutoff with their actual shares', () => {
    state.story.value!.levels[0]!.ranking.push(row('vulnerability_report_process', 11), row('static_analysis', 9))
    const wrapper = start()
    const passing = wrapper.get('[data-testid="badge-comparison"]').findAll('figure')[0]!
    expect(passing.findAll('li')).toHaveLength(4)
    expect(passing.text()).toContain('Vulnerability report process')
    expect(passing.text()).not.toContain('Static analysis')
    expect(passing.findAll('.share-value').map(item => item.text())).toEqual(['6.7%', '6.7%', '5.7%', '5.7%'])
    expect(passing.findAll('.share-count').map(item => item.text())).toEqual(['13 of 193', '13 of 193', '11 of 193', '11 of 193'])
    expect(wrapper.get('[aria-labelledby="badges-title"]').text()).not.toMatch(/including ties|all bars|share of each group/)
  })

  it('opens the exact continuity response group and forwards table selections through the same event', async () => {
    const wrapper = start()
    const group: ResponseGroup = { study: 'requirements', level: 'silver', remaining: 1, criterion: 'access_continuity', generation }
    const link = wrapper.get('[data-testid="continuity-responses"]')
    expect(responseGroupFromHash(link.attributes('href')!)).toEqual(group)
    for (const modifier of ['ctrlKey', 'metaKey', 'shiftKey', 'altKey']) {
      const click = new MouseEvent('click', { bubbles: true, cancelable: true, [modifier]: true })
      link.element.dispatchEvent(click)
      expect(click.defaultPrevented).toBe(false)
      expect(wrapper.emitted('responses')).toBeUndefined()
    }
    await link.trigger('click')
    expect(wrapper.emitted('responses')).toEqual([[group]])
    const other: ResponseGroup = { ...group, level: 'gold', remaining: 3, criterion: 'hardened_site' }
    wrapper.getComponent(ExplorerStub).vm.$emit('responses', other)
    expect(wrapper.emitted('responses')?.at(-1)).toEqual([other])
    delete state.story.value!.silver.snapshot.generation
    await nextTick()
    expect(wrapper.find('[data-testid="continuity-responses"]').exists()).toBe(false)
  })

  it('keeps zero distinct from missing values and empty populations', async () => {
    state.story.value!.silver.ranking[0] = row('access_continuity', 0)
    state.story.value!.wider[1]!.ranking = []
    state.story.value!.wider[2]!.cohort.denominator = 0
    state.story.value!.wider[2]!.ranking = [row('access_continuity', 0)]
    state.story.value!.levels[2]!.cohort.denominator = 0
    state.story.value!.levels[2]!.ranking = []
    const wrapper = start()
    expect(wrapper.get('.figure-stat').text()).toBe('0.0%')
    expect(wrapper.findAll('rect.continuity-unit')).toHaveLength(0)
    expect(wrapper.find('[data-testid="continuity-responses"]').exists()).toBe(false)
    const wider = wrapper.get('[data-testid="threshold-figure"]')
    expect(wider.findAll('.share-value').map(item => item.text())).toEqual(['0.0%', '—', '—'])
    expect(wider.findAll('.share-track i')).toHaveLength(1)
    expect(wrapper.get('[data-testid="badge-comparison"]').findAll('figure')[2]!.text()).toContain('No projects in this group.')
    state.story.value!.silver.ranking = []
    await nextTick()
    expect(wrapper.get('[data-testid="story-empty"]').text()).toBe('Continuity is not listed in this publication.')
    state.story.value!.silver.cohort.denominator = 0
    await nextTick()
    expect(wrapper.get('[data-testid="story-empty"]').text()).toContain('No projects are exactly one requirement short of Silver')
    expect(wrapper.find('[data-testid="continuity-figure"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="threshold-figure"]').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/NaN|Infinity/)
  })

  it('uses a proportional bar for large groups without changing the meaning of the displayed counts', () => {
    state.story.value!.silver.cohort.denominator = 1000
    state.story.value!.silver.ranking[0] = row('access_continuity', 720)
    const wrapper = start()
    const figure = wrapper.get('[data-testid="continuity-figure"]')
    expect(figure.get('.figure-stat').text()).toBe('72.0%')
    expect(figure.find('svg').exists()).toBe(false)
    expect(figure.get('.continuity-proportion i').attributes('style')).toContain('width: 72%')
    expect(figure.text()).not.toContain('Each square')
    expect(figure.text()).toContain('280 another requirement')
  })

  it('shows a retry instead of partial figures, then renders the table when the publication is ready', async () => {
    state.story.value = null; state.busy.value = true
    const wrapper = start()
    expect(wrapper.get('[role="status"]').text()).toContain('Reading the findings')
    expect(wrapper.find('[data-testid="badge-comparison"]').exists()).toBe(false)
    expect(explorerMounts).toBe(0)
    state.busy.value = false; state.error.value = 'Comparison unavailable'
    await nextTick()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(wrapper.get('[role="alert"]').text()).toContain('Comparison unavailable')
    await wrapper.get('[role="alert"] button').trigger('click')
    expect(state.load).toHaveBeenCalledOnce()
    state.error.value = ''; state.story.value = fixture()
    await nextTick()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="story-explorer"]').isVisible()).toBe(true)
    expect(explorerMounts).toBe(1)
  })
})
