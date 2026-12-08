import { afterEach, describe, expect, it } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import YesNoToggle from './YesNoToggle.vue'

enableAutoUnmount(afterEach)

describe('YesNoToggle', () => {
  it.each(['any', 'yes', 'no'] as const)('renders %s and emits selection or release without changing controlled state', async modelValue => {
    const wrapper = mount(YesNoToggle, { props: { modelValue }, attrs: { 'aria-label': 'Example filter' } })
    expect(wrapper.attributes('role')).toBe('group')
    expect(wrapper.attributes('aria-label')).toBe('Example filter')
    for (const value of ['yes', 'no']) {
      const button = wrapper.get(`[data-value="${value}"]`)
      expect(button.attributes('aria-pressed')).toBe(String(modelValue === value))
      await button.trigger('click')
      expect(wrapper.emitted('update:modelValue')!.at(-1)).toEqual([modelValue === value ? 'any' : value])
      expect(button.attributes('aria-pressed')).toBe(String(modelValue === value))
    }
    await wrapper.setProps({ modelValue: 'yes' })
    expect(wrapper.get('[data-value="yes"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-value="no"]').attributes('aria-pressed')).toBe('false')
  })

  it('describes selecting and clearing each choice while preserving the group label', async () => {
    const wrapper = mount(YesNoToggle, { attrs: { 'aria-labelledby': 'filter-question' } })
    expect(wrapper.attributes('aria-labelledby')).toBe('filter-question')
    const yes = wrapper.get('[data-value="yes"]'), no = wrapper.get('[data-value="no"]')
    expect(yes.text()).toBe('Yes')
    expect(no.text()).toBe('No')
    expect(yes.attributes('title')).toBe('Select Yes')
    expect(no.attributes('title')).toBe('Select No')
    await wrapper.setProps({ modelValue: 'yes' })
    expect(yes.attributes('title')).toBe('Clear Yes filter')
    expect(no.attributes('title')).toBe('Select No')
    await wrapper.setProps({ modelValue: 'no' })
    expect(yes.attributes('title')).toBe('Select Yes')
    expect(no.attributes('title')).toBe('Clear No filter')
  })

  it.each(['any', 'yes', 'no'] as const)('disables both native controls without emitting for %s', async modelValue => {
    const wrapper = mount(YesNoToggle, { props: { modelValue, disabled: true } })
    for (const button of wrapper.findAll('button')) {
      expect(button.element.disabled).toBe(true)
      button.element.click()
      await button.trigger('click')
    }
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    await wrapper.setProps({ disabled: false })
    const yes = wrapper.get('button[data-value="yes"]')
    expect((yes.element as HTMLButtonElement).disabled).toBe(false)
    await yes.trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[modelValue === 'yes' ? 'any' : 'yes']])
  })
})
