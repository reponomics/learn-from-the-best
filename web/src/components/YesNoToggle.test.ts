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
})
