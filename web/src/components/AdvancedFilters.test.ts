import { afterEach, describe, expect, it } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import YesNoToggle from './YesNoToggle.vue'
import { requirementPairs } from '../advanced-filters'
import AdvancedFilters from './AdvancedFilters.vue'
import { defaults } from '../search'
import type { AdvancedFilters as AdvancedFilterValues, Filters } from '../types'

enableAutoUnmount(afterEach)
function start(advanced: AdvancedFilterValues = {}) {
  return mount(AdvancedFilters, { props: { filters: { ...defaults(), advanced } } })
}
async function select(wrapper: ReturnType<typeof start>, field: string, value: string) {
  await wrapper.get(`[data-testid="advanced-${field}"] button[data-value="${value}"]`).trigger('click')
  const filters = wrapper.emitted('update:filters')!.at(-1)![0] as Filters
  await wrapper.setProps({ filters })
  return filters
}

describe('advanced filter controls', () => {
  it.each(['justification_present', 'justification_length', 'justification_url'] as const)('toggles and switches %s with neither button selected for an unconstrained answer', async field => {
    const wrapper = start(field === 'justification_present' ? {} : field === 'justification_length' ? { justification_present: 'yes' } : { justification_present: 'yes', justification_length: 'yes' })
    const group = wrapper.get(`[data-testid="advanced-${field}"]`)
    expect(group.attributes('role')).toBe('group')
    expect(group.findAll('button')).toHaveLength(2)
    expect(group.findAll('[aria-pressed="true"]')).toHaveLength(0)
    for (const [click, selected] of [['yes', 'yes'], ['yes', undefined], ['no', 'no'], ['no', undefined], ['yes', 'yes'], ['no', 'no'], ['yes', 'yes']] as const) {
      const filters = await select(wrapper, field, click)
      expect(filters.advanced?.[field]).toBe(selected)
      expect(group.findAll('[aria-pressed="true"]')).toHaveLength(selected ? 1 : 0)
      if (selected) expect(group.get(`[data-value="${selected}"]`).attributes('aria-pressed')).toBe('true')
    }
  })

  it.each(requirementPairs)('preserves dependencies when toggling %s and %s', async (broader, stronger) => {
    const wrapper = start({ justification_present: 'yes' })
    await select(wrapper, stronger, 'yes')
    for (const field of [broader, stronger]) expect(wrapper.get(`[data-testid="advanced-${field}"] [data-value="yes"]`).attributes('aria-pressed')).toBe('true')
    const released = await select(wrapper, broader, 'yes')
    expect(released.advanced).toEqual({ justification_present: 'yes' })
    await select(wrapper, broader, 'no')
    for (const field of [broader, stronger]) expect(wrapper.get(`[data-testid="advanced-${field}"] [data-value="no"]`).attributes('aria-pressed')).toBe('true')
    const cleared = await select(wrapper, stronger, 'no')
    expect(cleared.advanced).toEqual({ justification_present: 'yes' })
    await select(wrapper, broader, 'no')
    const switched = await select(wrapper, stronger, 'yes')
    expect(switched.advanced).toEqual({ justification_present: 'yes', [broader]: 'yes', [stronger]: 'yes' })
  })

  it('starts collapsed with neutral criterion controls and only the first justification question', async () => {
    const wrapper = start()
    expect(wrapper.get('[data-testid="advanced-toggle"]').attributes('aria-expanded')).toBe('false')
    await wrapper.get('[data-testid="advanced-toggle"]').trigger('click')
    expect(wrapper.get('[data-testid="advanced-toggle"]').attributes('aria-expanded')).toBe('true')
    expect(wrapper.findAllComponents(YesNoToggle)).toHaveLength(5)
    expect(wrapper.findAllComponents(YesNoToggle).every(field => field.props('modelValue') === 'any')).toBe(true)
    expect(wrapper.find('[data-testid="advanced-justification_present"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="advanced-justification_length"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="advanced-justification_url"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="advanced-filter-pills"]').exists()).toBe(false)
  })

  it('keeps criterion labels inert and removes pills without toggling the disclosure', async () => {
    const wrapper = start({ met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' })
    const toggle = wrapper.get('[data-testid="advanced-toggle"]')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(wrapper.find('.requirement-field label').exists()).toBe(false)
    expect(wrapper.findAll('.requirement-field [role="group"]').map(control => wrapper.get(`#${control.attributes('aria-labelledby')}`).text())).toEqual([
      'N/A allowed', 'Justification required for N/A', 'Justification required for Met', 'URL required for Met',
    ])
    const pill = wrapper.get('[data-testid="advanced-pill-justification_length"]')
    expect(pill.element.tagName).toBe('BUTTON')
    expect(toggle.element.contains(pill.element)).toBe(false)
    await pill.trigger('click')
    const updated = wrapper.emitted('update:filters')!.at(-1)![0] as Filters
    expect(updated.advanced).toEqual({ met_justification_required: 'yes', met_url_required: 'yes', justification_present: 'yes' })
    await wrapper.setProps({ filters: updated })
    expect(wrapper.find('[data-testid="advanced-pill-justification_url"]').exists()).toBe(false)
    expect(toggle.attributes('aria-expanded')).toBe('true')
    await toggle.trigger('click')
    await wrapper.get('[data-testid="advanced-pill-met_url_required"]').trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('false')
  })

  it('reveals neutral follow-ups and clears descendants when their parent changes', async () => {
    const wrapper = start()
    await select(wrapper, 'justification_present', 'yes')
    expect(wrapper.findAll('[data-testid="advanced-justification_length"] [aria-pressed="true"]')).toHaveLength(0)
    await select(wrapper, 'justification_length', 'yes')
    expect(wrapper.findAll('[data-testid="advanced-justification_url"] [aria-pressed="true"]')).toHaveLength(0)
    await select(wrapper, 'justification_url', 'no')
    expect(wrapper.get('[data-testid="advanced-pill-justification_length"]').text()).toBe('5+ ✓')
    expect(wrapper.get('[data-testid="advanced-pill-justification_url"]').attributes('aria-label')).toBe('Remove Contains URL-like text: No')
    const short = await select(wrapper, 'justification_length', 'no')
    expect(short.advanced).toEqual({ justification_present: 'yes', justification_length: 'no' })
    expect(wrapper.find('[data-testid="advanced-justification_url"]').exists()).toBe(false)
    const empty = await select(wrapper, 'justification_present', 'no')
    expect(empty.advanced).toEqual({ justification_present: 'no' })
    expect(wrapper.find('[data-testid="advanced-justification_length"]').exists()).toBe(false)
    await select(wrapper, 'justification_present', 'no')
    expect(wrapper.find('[data-testid="advanced-filter-pills"]').exists()).toBe(false)
  })

  it('preserves criterion filters and other filters while changing justification or clearing advanced controls', async () => {
    const wrapper = start({ met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'yes' })
    await wrapper.setProps({ filters: { ...wrapper.props('filters'), statuses: ['Met'] } })
    const neutral = await select(wrapper, 'justification_length', 'yes')
    expect(neutral.advanced).toEqual({ met_justification_required: 'yes', met_url_required: 'yes', justification_present: 'yes' })
    expect(neutral.statuses).toEqual(['Met'])
    expect(wrapper.get('[data-testid="advanced-pill-met_url_required"]').attributes('aria-label')).toBe('Remove URL required for Met: Yes')
    await select(wrapper, 'na_allowed', 'no')
    expect((wrapper.emitted('update:filters')!.at(-1)![0] as Filters).advanced?.na_allowed).toBe('no')
    await wrapper.get('[data-testid="advanced-clear"]').trigger('click')
    const cleared = wrapper.emitted('update:filters')!.at(-1)![0] as Filters
    expect(cleared.advanced).toEqual({})
    expect(cleared.statuses).toEqual(['Met'])
  })
})
