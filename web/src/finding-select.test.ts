import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ElSelect } from 'element-plus'
import FindingSelect from './components/FindingSelect.vue'

const options = [
  { value: 'alphabetic', label: 'Name' },
  { value: 42, label: 'Project count' },
  { value: false, label: 'Include all' },
]
let wrapper: ReturnType<typeof mount>
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
})
afterEach(() => {
  wrapper?.unmount()
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

describe('finding select', () => {
  it('treats the empty string as an explicit filter option', async () => {
    const all = { value: '', label: 'All reasons' }
    wrapper = mount(FindingSelect, { attachTo: document.body, props: { id: 'reason', label: 'Reason', modelValue: '', options: [all, { value: 'url', label: 'URL missing' }] } })
    await flushPromises()
    expect(wrapper.text()).toContain(all.label)
    await wrapper.setProps({ modelValue: 'url' })
    const input = wrapper.get('[role="combobox"]')
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await flushPromises()
    const allOption = Array.from(document.querySelectorAll<HTMLElement>('[role="option"]')).find(option => option.textContent === all.label)!
    allOption.click()
    await flushPromises()
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([''])
  })

  it('labels the combobox and preserves typed values when choosing with the keyboard', async () => {
    wrapper = mount(FindingSelect, { attachTo: document.body, props: { id: 'pilot-sort', label: 'Sort by', modelValue: options[0]!.value, options } })
    await flushPromises()
    const input = wrapper.get('[role="combobox"]')
    expect(input.attributes('id')).toBe('pilot-sort')
    expect(input.attributes('aria-label')).toBe('Sort by')
    input.element.dispatchEvent(new FocusEvent('focus'))
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await flushPromises()
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await input.trigger('keydown', { key: 'Enter', code: 'Enter' })
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([options[1]!.value])
    await wrapper.setProps({ modelValue: options[1]!.value })
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await flushPromises()
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await input.trigger('keydown', { key: 'Enter', code: 'Enter' })
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([options[2]!.value])
  })

  it('closes its list with Escape without changing the selected value', async () => {
    wrapper = mount(FindingSelect, { attachTo: document.body, props: { id: 'pilot-dismiss', label: 'Study', modelValue: options[0]!.value, options } })
    const input = wrapper.get('[role="combobox"]')
    await input.trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await flushPromises()
    expect(input.attributes('aria-expanded')).toBe('true')
    await input.trigger('keydown', { key: 'Escape', code: 'Escape' })
    expect(input.attributes('aria-expanded')).toBe('false')
    expect(wrapper.getComponent(ElSelect).props('modelValue')).toBe(options[0]!.value)
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })
})
