import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ElDatePicker, ElSlider } from 'element-plus'
import { flushPromises, mount } from '@vue/test-utils'
import CategoryFilter from './CategoryFilter.vue'
import FilterPanel from './FilterPanel.vue'
import ProgressFilter from './ProgressFilter.vue'
import LookupField from './LookupField.vue'
import { defaults } from '../search'
import type { Filters } from '../types'

beforeEach(() => { vi.useFakeTimers(); vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ languages: [] }) })) })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
function render(filters = defaults()) { return mount(FilterPanel, { attachTo: document.body, props: { filters } }) }
async function tab(wrapper: ReturnType<typeof render>, group: string) { await wrapper.get(`[data-testid="filter-${group}-tab"]`).trigger('click') }

describe('inline filter panels', () => {
  it('mounts only active controls and supports arrow, Home, and End tab selection', async () => {
    const wrapper = render()
    expect(wrapper.findAllComponents(LookupField)).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(200)
    expect(fetch).not.toHaveBeenCalled()
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'ArrowLeft' })
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Date')
    expect(wrapper.findAllComponents(ElDatePicker)).toHaveLength(2)
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'Home' })
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Badge series')
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'End' })
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Date')
    wrapper.unmount()
  })

  it('keeps navigation keys inside the tab strip and leaves input caret shortcuts alone', async () => {
    const wrapper = render({ ...defaults(), languages: [{ id: 'rust', label: 'Rust' }] })
    expect(wrapper.get('[data-testid="filter-tabs"]').attributes()).toMatchObject({ role: 'group', 'aria-label': 'Narrow by' })
    expect(wrapper.get('[data-testid="filter-language-tab"]').text()).toContain('Language, set: Rust')
    await tab(wrapper, 'language')
    const caret = new KeyboardEvent('keydown', { key: 'Home', bubbles: true, cancelable: true })
    wrapper.get('[data-testid="lookup-languages"]').element.dispatchEvent(caret)
    expect(caret.defaultPrevented).toBe(false)
    const preventScroll = vi.spyOn(KeyboardEvent.prototype, 'preventDefault')
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'ArrowRight', code: 'ArrowRight' })
    expect(preventScroll).toHaveBeenCalled()
    preventScroll.mockRestore()
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Project')
    wrapper.unmount()
  })

  it('selects series and criterion levels independently and clears only their scope', async () => {
    let filters: Filters = { ...defaults(), metal: [300, 300] as [number, number], baseline: [200, 300] as [number, number] }
    const wrapper = render(filters)
    async function accept() {
      filters = wrapper.emitted('update:filters')?.at(-1)?.[0] as typeof filters
      await wrapper.setProps({ filters })
    }
    await wrapper.get('[data-testid="filter-metal-level-silver"]').get('input').setValue(false)
    await accept()
    await wrapper.get('[data-testid="filter-baseline-level-baseline-1"]').get('input').setValue(false)
    await accept()
    expect(filters).toMatchObject({ metalLevel: ['passing', 'gold'], baselineLevel: ['baseline-2', 'baseline-3'] })
    await wrapper.get('[data-testid="filter-series-metal"]').trigger('click')
    await accept()
    expect(filters).toMatchObject({ metalLevel: 'all', baselineLevel: ['baseline-2', 'baseline-3'] })
    await wrapper.get('[data-testid="filter-series-metal"]').trigger('click')
    await accept()
    expect(filters.metalLevel).toBe('none')
    await wrapper.get('[data-testid="filter-metal-level-gold"]').get('input').setValue(true)
    await accept()
    expect(filters.metalLevel).toEqual(['gold'])
    await wrapper.get('[data-testid="filter-metal-level-gold"]').get('input').setValue(false)
    await accept()
    expect(filters.metalLevel).toBe('none')
    await wrapper.get('[data-testid="filter-series-baseline"]').trigger('click')
    await accept()
    await wrapper.get('[data-testid="filter-baseline-level-baseline-3"]').get('input').setValue(false)
    await accept()
    await wrapper.get('[data-testid="filter-baseline-level-baseline-3"]').get('input').setValue(true)
    await accept()
    expect(filters.baselineLevel).toBe('all')
    await wrapper.get('[data-testid="filter-series-clear"]').trigger('click')
    await accept()
    expect(filters).toMatchObject({ metalLevel: 'all', baselineLevel: 'all', metal: [300, 300], baseline: [200, 300] })
    wrapper.unmount()
  })

  it('keeps both progress filters available when a response series is excluded', async () => {
    const wrapper = render({ ...defaults(), metalLevel: 'none' })
    await wrapper.get('[data-testid="filter-score-tab"]').trigger('click')
    await wrapper.getComponent('[data-testid="filter-metal-progress"]').getComponent(ElSlider).setValue([300, 300])
    const filters = wrapper.emitted('update:filters')?.at(-1)?.[0] as ReturnType<typeof defaults>
    await wrapper.setProps({ filters })
    await wrapper.getComponent('[data-testid="filter-baseline-progress"]').getComponent(ElSlider).setValue([200, 300])
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ metalLevel: 'none', metal: [300, 300], baseline: [200, 300] })
    wrapper.unmount()
  })

  it('keeps chosen project/language/criterion separate from the main search', async () => {
    const wrapper = render()
    await tab(wrapper, 'criterion')
    wrapper.getComponent(LookupField).vm.$emit('choose', { criterion: { id: 'hardening' } })
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ criteria: [{ id: 'hardening' }], metalLevel: 'all', baselineLevel: 'all' })
    await tab(wrapper, 'language')
    await wrapper.get('[data-testid="filter-language-c++"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ languages: [{ id: 'c++', label: 'C++' }] })
    await wrapper.setProps({ filters: { ...defaults(), languages: [{ id: 'c++', label: 'C++' }] } })
    await wrapper.get('[data-testid="filter-language-remove-c++"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ languages: [] })
    await tab(wrapper, 'project')
    wrapper.getComponent(LookupField).vm.$emit('choose', { project: { id: 63, name: 'curl' } })
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ projects: [{ id: 63 }] })
    wrapper.unmount()
  })

  it('keeps project filtering independent of justification mode and dates', async () => {
    const wrapper = render({ ...defaults(), projects: [{ id: 63, name: 'curl' }], includeEmpty: true })
    await tab(wrapper, 'project')
    expect(wrapper.find('input[type=checkbox]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="filter-projects-only"]').exists()).toBe(false)
    expect(wrapper.findComponent(LookupField).exists()).toBe(true)
    await tab(wrapper, 'date')
    await wrapper.findAllComponents(ElDatePicker).find(picker => picker.props('id') === 'filter-date-from')!.setValue('2026-01-01')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ dateFrom: '2026-01-01', includeEmpty: true })
    wrapper.unmount()
  })

  it('does not expose incompatible response scope in a matching-project query', async () => {
    const wrapper = render({ ...defaults(), conditions: [{ criterion: 'hardening', status: 'Met' }] })
    expect(wrapper.find('input[type=radio]').exists()).toBe(false)
    await wrapper.get('[data-testid=filter-criterion-tab]').trigger('click')
    expect(wrapper.findComponent(LookupField).exists()).toBe(false)
    await wrapper.get('[data-testid=filter-score-tab]').trigger('click')
    expect(wrapper.findAllComponents(ProgressFilter)).toHaveLength(2)
    wrapper.unmount()
  })

  it('clears score and participation together while retaining other groups', async () => {
    const wrapper = render({ ...defaults(), metal: [100, 300], baseline: [0, 200], baselineAnswered: '1', languages: [{ id: 'rust', label: 'Rust' }] })
    await wrapper.get('[data-testid="filter-score-tab"]').trigger('click')
    await wrapper.get('[data-testid="filter-score-clear"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ metal: null, baseline: null, baselineAnswered: '', languages: [{ id: 'rust' }] })
    await wrapper.get('[data-testid="filters-clear-all"]').trigger('click')
    expect(wrapper.emitted('clear-filters')).toHaveLength(1)
    wrapper.unmount()
  })
})

describe('dual progress slider', () => {
  it('keeps inclusive bounds, permits equality, and labels both keyboard handles', async () => {
    const wrapper = mount(ProgressFilter, { props: { modelValue: [100, 200], label: 'Metal badge', gold: true } })
    const slider = wrapper.getComponent(ElSlider)
    expect(slider.props()).toMatchObject({ min: 0, max: 300, range: true, rangeStartLabel: 'Minimum Metal badge progress', rangeEndLabel: 'Maximum Metal badge progress' })
    await wrapper.get('[role=slider][aria-label="Minimum Metal badge progress"]').trigger('keydown', { key: 'ArrowRight', code: 'ArrowRight' })
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([[101, 200]])
    await slider.setValue([250, 250])
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([[250, 250]])
    await wrapper.setProps({ modelValue: [250, 250] })
    expect(wrapper.text()).toContain('250–250%')
    await slider.setValue([50, 200])
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([[50, 200]])
    wrapper.unmount()
    await flushPromises()
  })
})

describe('filter selection lifecycle', () => {
  it('removes individual selections without clearing unrelated filters', async () => {
    const filters: Filters = {
      ...defaults(), criteria: [{ id: 'test' }], languages: [{ id: 'rust', label: 'Rust' }],
      projects: [{ id: 42, name: null }], includeEmpty: true, baselineAnswered: '0',
    }
    const wrapper = render(filters)
    expect(wrapper.get('[data-testid="filter-project-tab"]').text()).toContain('Project 42')
    expect(wrapper.get('[data-testid="filter-score-tab"]').text()).toContain('no Baseline answers')
    await tab(wrapper, 'criterion')
    await wrapper.get('[data-testid="filter-criterion-remove-test"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toEqual({ ...filters, criteria: [] })
    await tab(wrapper, 'language')
    await wrapper.get('[data-testid="filter-language-remove-rust"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toEqual({ ...filters, languages: [] })
    await tab(wrapper, 'project')
    expect(wrapper.get('[data-testid="filter-selection"]').text()).toContain('Project 42')
    await wrapper.get('[data-testid="filter-project-remove-42"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toEqual({ ...filters, projects: [] })
    wrapper.unmount()
  })

  it('chooses lookup results and resets the accepted lookup terms', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementation(async (url: string) => ({
      ok: true, json: async () => url.includes('/criteria') ? { criteria: [{ id: 'test', description: 'Test policy' }] }
        : url.includes('/languages') ? { languages: [{ id: 'haskell', label: 'Haskell' }] }
          : { projects: [{ id: 42, name: 'Fixture' }] },
    })))
    const wrapper = render({ ...defaults(), metalLevel: 'none', baselineLevel: ['baseline-2'] })
    for (const [group, field, term] of [['criterion', 'criteria', 'test'], ['language', 'languages', 'haskell'], ['project', 'projects', 'Fixture']] as const) {
      await tab(wrapper, group)
      const input = wrapper.get(`[data-testid="lookup-${field}"]`)
      await input.setValue(term)
      await vi.advanceTimersByTimeAsync(160)
      await flushPromises()
      await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
      await input.trigger('keydown', { key: 'Enter', code: 'Enter' })
      const updated = wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters
      expect(updated[field]).toBeTruthy()
      expect(wrapper.get(`[data-testid="lookup-${field}"]`).element).toHaveProperty('value', '')
      if (field === 'criteria') expect(updated).toMatchObject({ criteria: [{ id: 'test' }], metalLevel: 'all', baselineLevel: 'all' })
      if (field === 'languages') expect(updated.languages).toEqual([{ id: 'haskell', label: 'Haskell' }])
      if (field === 'projects') expect(updated.projects).toEqual([{ id: 42, name: 'Fixture' }])
    }
    wrapper.unmount()
  })

  it.each([
    { group: 'criterion', field: 'criteria' as const, values: [{ id: 'test' }, { id: 'hardening' }], kind: 'criterion', remove: 'Remove criterion test' },
    { group: 'language', field: 'languages' as const, values: [{ id: 'rust', label: 'Rust' }, { id: 'haskell', label: 'Haskell' }], kind: 'language', remove: 'Remove language Rust' },
    { group: 'project', field: 'projects' as const, values: [{ id: 42, name: 'First' }, { id: 43, name: 'Second' }], kind: 'project', remove: 'Remove project First' },
  ])('adds multiple $field, deduplicates choices, and removes one selection', async ({ group, field, values, kind }) => {
    const wrapper = render({ ...defaults(), includeEmpty: true })
    await tab(wrapper, group)
    async function accept() {
      await wrapper.setProps({ filters: wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters })
    }
    for (const value of [values[0], values[1], values[0]]) {
      wrapper.getComponent(LookupField).vm.$emit('choose', { [kind]: value })
      await accept()
      expect(wrapper.findComponent(LookupField).exists()).toBe(true)
    }
    expect(wrapper.props('filters')[field]).toHaveLength(values.length)
    for (const value of values) expect(wrapper.props('filters')[field]).toContainEqual(value)
    expect(wrapper.findAll('[data-testid="filter-selection"]')).toHaveLength(values.length)
    await wrapper.get(`[data-testid="filter-${kind}-remove-${values[0]!.id}"]`).trigger('click')
    await accept()
    expect(wrapper.props('filters')[field]).toEqual([values[1]])
    expect(wrapper.props('filters').includeEmpty).toBe(true)
    await wrapper.get(`[data-testid="filter-${kind}-clear"]`).trigger('click')
    await accept()
    expect(wrapper.props('filters')[field]).toEqual([])
    wrapper.unmount()
  })

  it.each([
    { group: 'criterion', option: { criterion: { id: 'hardening' } }, remove: 'Remove criterion hardening' },
    { group: 'language', option: { language: { id: 'rust', label: 'Rust' } }, remove: 'Remove language Rust' },
    { group: 'project', option: { project: { id: 43, name: 'Second' } }, remove: 'Remove project Second' },
  ])('reveals a newly selected chip in tab $group without scrolling on removal', async ({ group, option, remove }) => {
    const descriptor = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView')
    const scroll = vi.fn()
    Object.defineProperty(Element.prototype, 'scrollIntoView', { configurable: true, value: scroll })
    const wrapper = render({ ...defaults(), criteria: [{ id: 'test' }], languages: [{ id: 'haskell', label: 'Haskell' }], projects: [{ id: 42, name: 'First' }] })
    try {
      await tab(wrapper, group)
      expect(scroll).not.toHaveBeenCalled()
      wrapper.getComponent(LookupField).vm.$emit('choose', option)
      await wrapper.setProps({ filters: wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters })
      await flushPromises()
      expect(scroll).toHaveBeenCalledExactlyOnceWith({ block: 'nearest', inline: 'end' })
      expect((scroll.mock.contexts[0] as HTMLElement).contains(wrapper.get(`[aria-label="${remove}"]`).element)).toBe(true)
      await wrapper.get(`[aria-label="${remove}"]`).trigger('click')
      await wrapper.setProps({ filters: wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters })
      await flushPromises()
      expect(scroll).toHaveBeenCalledTimes(1)
      expect(wrapper.find(`[aria-label="${remove}"]`).exists()).toBe(false)
    } finally {
      wrapper.unmount()
      if (descriptor) Object.defineProperty(Element.prototype, 'scrollIntoView', descriptor)
      else Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
    }
  })

  it('toggles common languages independently without replacing other choices', async () => {
    const wrapper = render({ ...defaults(), languages: [{ id: 'haskell', label: 'Haskell' }] })
    await tab(wrapper, 'language')
    async function toggle(name: string) {
      await wrapper.get(`[data-testid="filter-language-${name}"]`).trigger('click')
      await wrapper.setProps({ filters: wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters })
    }
    await toggle('rust')
    await toggle('python')
    expect(wrapper.props('filters').languages.map(value => value.id)).toEqual(['haskell', 'rust', 'python'])
    expect(wrapper.find('[data-testid="filter-language-remove-rust"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="filter-language-remove-python"]').exists()).toBe(true)
    await wrapper.get('[data-testid="filter-language-remove-rust"]').trigger('click')
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters })
    expect(wrapper.props('filters').languages.map(value => value.id)).toEqual(['haskell', 'python'])
    expect(wrapper.get('[data-testid="filter-language-rust"]').attributes('aria-pressed')).toBe('false')
    wrapper.unmount()
  })

  it('updates either date bound and clears the date group without losing other selections', async () => {
    let filters: Filters = { ...defaults(), languages: [{ id: 'c', label: 'C' }], dateTo: '2026-12-01' }
    const wrapper = render(filters)
    async function accept() {
      filters = wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters
      await wrapper.setProps({ filters })
    }
    expect(wrapper.get('[data-testid="filter-date-tab"]').text()).toContain('Updated, any date to 2026-12-01')
    await tab(wrapper, 'date')
    await wrapper.get('[data-testid="filter-date-field-created_at"]').get('input').setValue(true)
    await accept()
    expect(filters.dateField).toBe('created_at')
    await wrapper.findAllComponents(ElDatePicker).find(picker => picker.props('id') === 'filter-date-from')!.setValue('2026-01-01')
    await accept()
    await wrapper.findAllComponents(ElDatePicker).find(picker => picker.props('id') === 'filter-date-to')!.setValue('2026-06-30')
    await accept()
    expect(wrapper.get('[data-testid="filter-date-tab"]').text()).toContain('Created, 2026-01-01 to 2026-06-30')
    await wrapper.get('[data-testid="filter-date-clear"]').trigger('click')
    await accept()
    expect(filters).toMatchObject({ dateField: 'updated_at', dateFrom: '', dateTo: '', languages: [{ id: 'c' }] })
    await wrapper.findAllComponents(ElDatePicker).find(picker => picker.props('id') === 'filter-date-from')!.setValue(null)
    await accept()
    await wrapper.findAllComponents(ElDatePicker).find(picker => picker.props('id') === 'filter-date-to')!.setValue(null)
    await accept()
    expect(filters).toMatchObject({ dateFrom: '', dateTo: '' })
    expect(wrapper.get('[data-testid="filter-date-clear"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('wraps keyboard navigation forward and ignores unrelated keys', async () => {
    const wrapper = render()
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'End' })
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'ArrowRight' })
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Badge series')
    await wrapper.get('[role=tab][aria-selected=true]').trigger('keydown', { key: 'Tab' })
    expect(wrapper.get('[role=tab][aria-selected=true]').text()).toBe('Badge series')
    wrapper.unmount()
  })

  it('clears the project group while retaining the global justification mode', async () => {
    const wrapper = render({ ...defaults(), projects: [{ id: 42, name: null }], includeEmpty: true })
    await tab(wrapper, 'project')
    await wrapper.get('[data-testid="filter-project-clear"]').trigger('click')
    expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ projects: [], includeEmpty: true })
    wrapper.unmount()
  })
})

it('applies and clears categories within Criterion while retaining other filters', async () => {
  vi.mocked(fetch).mockResolvedValue({ ok: true, json: async () => ({ categories: [{ id: 'baseline:Access Control', label: 'Access Control', track: 'baseline' }] }) } as Response)
  const filters: Filters = { ...defaults(), criteria: [{ id: 'OSPS-AC-01.01' }], languages: [{ id: 'c', label: 'C' }] }
  const wrapper = render(filters)
  await tab(wrapper, 'criterion')
  await flushPromises()
  await wrapper.getComponent(CategoryFilter).setValue(['baseline:Access Control'])
  const updated = wrapper.emitted('update:filters')?.at(-1)?.[0] as Filters
  expect(updated).toMatchObject({ categories: ['baseline:Access Control'], criteria: filters.criteria, languages: filters.languages })
  await wrapper.setProps({ filters: updated })
  expect(wrapper.getComponent(LookupField).props('categories')).toEqual(['baseline:Access Control'])
  expect(wrapper.get('[data-testid="filter-criterion-tab"]').text()).toContain('Access Control')
  await wrapper.get('[data-testid="filter-category-remove-baseline:Access Control"]').trigger('click')
  expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ categories: [], criteria: filters.criteria })
  await wrapper.get('[data-testid="filter-criterion-clear"]').trigger('click')
  expect(wrapper.emitted('update:filters')?.at(-1)?.[0]).toMatchObject({ categories: [], criteria: [], languages: filters.languages })
  wrapper.unmount()
})

describe('answer status filters', () => {
  it('selects points independently, marks the status tab, and clears only that group', async () => {
    const wrapper = render({ ...defaults(), statuses: ['Met'], advanced: { justification_present: 'yes' }, metalLevel: ['silver'], baselineLevel: 'none' })
    await tab(wrapper, 'status')
    const toggle = wrapper.get('[data-testid="filter-received-points"]')
    expect(toggle.findAll('[aria-pressed="true"]')).toHaveLength(0)
    expect(document.getElementById(toggle.attributes('aria-labelledby')!)?.textContent).toBe('Received points')
    async function accept() { await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters }) }
    await toggle.get('[data-value="no"]').trigger('click')
    await accept()
    expect(wrapper.props('filters')).toMatchObject({ statuses: ['Met'], advanced: { received_points: 'no', justification_present: 'yes' }, metalLevel: ['silver'] })
    expect(wrapper.get('[data-testid="filter-status-tab"]').text()).toContain('Received points: No')
    expect(toggle.get('[data-value="no"]').attributes('aria-pressed')).toBe('true')
    await toggle.get('[data-value="yes"]').trigger('click')
    await accept()
    expect(wrapper.props('filters').advanced?.received_points).toBe('yes')
    expect(wrapper.get('[data-testid="filter-status-tab"]').text()).toContain('Received points: Yes')
    await toggle.get('[data-value="yes"]').trigger('click')
    await accept()
    expect(wrapper.props('filters').advanced).toEqual({ justification_present: 'yes' })
    await toggle.get('[data-value="no"]').trigger('click')
    await accept()
    await wrapper.get('[data-testid="filter-status-clear"]').trigger('click')
    await accept()
    expect(wrapper.props('filters')).toMatchObject({ statuses: [], advanced: { justification_present: 'yes' }, metalLevel: ['silver'], baselineLevel: 'none' })
    expect(wrapper.get('[data-testid="filter-status-tab"]').attributes('data-set')).toBe('false')
    wrapper.unmount()
  })

  it('retains points when clearing advanced filters and can clear points without a status selection', async () => {
    const wrapper = render({ ...defaults(), advanced: { received_points: 'yes', justification_present: 'yes' } })
    await wrapper.get('[data-testid="advanced-clear"]').trigger('click')
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters })
    expect(wrapper.props('filters').advanced).toEqual({ received_points: 'yes' })
    expect(wrapper.find('[data-testid="advanced-filter-pills"]').exists()).toBe(false)
    await tab(wrapper, 'status')
    expect(wrapper.get('[data-testid="filter-status-clear"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="filter-status-clear"]').trigger('click')
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters })
    expect(wrapper.props('filters').advanced).toEqual({})
    expect(wrapper.get('[data-testid="filter-status-clear"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('combines selected statuses and clears them without changing justification mode or other facets', async () => {
    const wrapper = render({ ...defaults(), criteria: [{ id: 'test' }], metal: [100, 199] })
    await tab(wrapper, 'status')
    expect(wrapper.get('[aria-label="Answer status"]').findAll('input[type="checkbox"]')).toHaveLength(5)
    await wrapper.get('[data-testid="filter-status-unmet"] input').setValue(true)
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters })
    await wrapper.get('[data-testid="filter-status-unknown"] input').setValue(true)
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters })
    expect(wrapper.props('filters')).toMatchObject({ statuses: ['Unmet', '?'], includeEmpty: true, criteria: [{ id: 'test' }], metal: [100, 199] })
    expect(wrapper.get('[data-testid="filter-status-tab"]').text()).toContain('set: Unmet, ?')
    expect(wrapper.get('[data-testid="filter-status-unknown"] input').element).toHaveProperty('checked', true)
    await wrapper.get('[data-testid="filter-status-unmet"] input').setValue(false)
    await wrapper.setProps({ filters: wrapper.emitted('update:filters')!.at(-1)![0] as Filters })
    expect(wrapper.props('filters').statuses).toEqual(['?'])
    await wrapper.get('[data-testid="filter-status-clear"]').trigger('click')
    expect(wrapper.emitted('update:filters')!.at(-1)![0]).toMatchObject({ statuses: [], criteria: [{ id: 'test' }], metal: [100, 199], includeEmpty: true })
    wrapper.unmount()
  })

  it('retains All responses and exposes every recorded status with a clear label', async () => {
    const wrapper = render({ ...defaults(), includeEmpty: true, statuses: ['Met', 'N/A', 'No status'] })
    await tab(wrapper, 'status')
    expect(wrapper.get('[role="group"][aria-label="Answer status"]').text()).toContain('Unanswered')
    expect(wrapper.get('[data-testid="filter-status-none"]').text()).toContain('No status')
    expect(wrapper.find('.status-empty-note').exists()).toBe(false)
    await wrapper.get('[data-testid="filter-status-na"] input').setValue(false)
    expect(wrapper.emitted('update:filters')!.at(-1)![0]).toMatchObject({ statuses: ['Met', 'No status'], includeEmpty: true })
    wrapper.unmount()
  })

  it('keeps answer statuses out of project-condition matching', async () => {
    const wrapper = render({ ...defaults(), conditions: [{ criterion: 'test', status: 'Met' }] })
    await tab(wrapper, 'status')
    expect(wrapper.text()).toContain('Answer status filters apply to responses')
    expect(wrapper.find('[data-testid="filter-status-met"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="filter-received-points"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

it('shows and removes the project group independently of the response criterion and answer status', async () => {
  const responseGroup = { study: 'requirements', level: 'silver', remaining: 1, criterion: 'access_continuity', generation: 'a'.repeat(64) } as const
  const filters = { ...defaults(), responseGroup, criteria: [{ id: 'access_continuity' }], statuses: ['Unmet'] as ['Unmet'], includeEmpty: true }
  const wrapper = render(filters)
  expect(wrapper.get('[data-testid="response-group-context"]').text()).toContain('Silver · 1 left · access_continuity')
  await wrapper.get('[data-testid="filter-response-group-remove"]').trigger('click')
  expect(wrapper.emitted('update:filters')!.at(-1)![0]).toEqual({ ...filters, responseGroup: null })
  wrapper.unmount()
})
