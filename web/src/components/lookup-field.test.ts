import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import LookupField from './LookupField.vue'
import { defineComponent } from 'vue'

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
async function settle() { await vi.advanceTimersByTimeAsync(160); await flushPromises() }
function matches() {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    projects: [{ id: 1, name: 'First', repo_url: 'https://example.org/first' }, { id: 2, name: 'Second' }],
  }) }))
}

describe('lookup field interaction', () => {
  it('gives each lookup unique relationships and supports keyboard selection and dismissal', async () => {
    const criterion = { id: crypto.randomUUID(), description: 'A matching criterion' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ criteria: [criterion] }) }))
    const wrapper = mount(defineComponent({
      components: { LookupField },
      template: '<div><LookupField model-value="query" target="criteria" label="First criterion" /><LookupField model-value="query" target="criteria" label="Second criterion" /></div>',
    }))
    const fields = wrapper.findAllComponents(LookupField)
    const input = fields[0]!.get('[data-testid="lookup-criteria"]')
    const second = fields[1]!.get('[data-testid="lookup-criteria"]')
    expect(input.attributes('aria-controls')).not.toBe(second.attributes('aria-controls'))
    await input.trigger('focus'); await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBe(fields[0]!.get('[role="option"]').attributes('id'))
    await input.trigger('keydown', { key: 'Enter' })
    expect(fields[0]!.emitted('choose')?.[0]?.[0]).toMatchObject({ criterion })
    expect(fields[0]!.find('[role="listbox"]').exists()).toBe(false)
    await input.trigger('focus'); await settle()
    await input.trigger('keydown', { key: 'Escape' })
    expect(input.attributes('aria-expanded')).toBe('false')
    wrapper.unmount()
  })

  it('exposes focus, emits edited terms and keeps generated input/list identifiers consistent', async () => {
    matches()
    const host = document.createElement('div')
    document.body.append(host)
    const wrapper = mount(LookupField, { attachTo: host, props: { modelValue: 'project', target: 'projects', label: 'Find project' } })
    wrapper.vm.focus()
    await settle()
    const input = wrapper.get('[data-testid^="lookup-"][role="combobox"]')
    expect(document.activeElement).toBe(input.element)
    expect(input.attributes('id')).toBeTruthy()
    expect(input.attributes('aria-controls')).toBe(wrapper.get('[role=listbox]').attributes('id'))
    await input.setValue('another')
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual(['another'])
    await wrapper.get('[data-testid="lookup-field"]').trigger('focusout', { relatedTarget: input.element })
    expect(wrapper.find('[role=listbox]').exists()).toBe(true)
    await wrapper.get('[data-testid="lookup-field"]').trigger('focusout', { relatedTarget: null })
    expect(wrapper.find('[role=listbox]').exists()).toBe(false)
    wrapper.unmount(); host.remove()
  })

  it('clamps keyboard selection, scrolls the active result, and chooses on Enter', async () => {
    matches()
    const wrapper = mount(LookupField, { props: { id: 'project-picker', modelValue: 'project', target: 'projects', label: 'Find project' } })
    const input = wrapper.get('[data-testid^="lookup-"][role="combobox"]')
    await input.trigger('focus')
    await settle()
    const scroll = vi.fn()
    wrapper.get('[data-testid="lookup-projects-option-2"]').element.scrollIntoView = scroll
    await input.trigger('keydown', { key: 'ArrowUp' })
    expect(input.attributes('aria-activedescendant')).toBe(wrapper.get('[data-testid="lookup-projects-option-1"]').attributes('id'))
    await input.trigger('keydown', { key: 'ArrowDown' })
    await flushPromises()
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBe(wrapper.get('[data-testid="lookup-projects-option-2"]').attributes('id'))
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')?.at(-1)?.[0]).toMatchObject({ project: { id: 2 } })
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    expect(wrapper.find('[role=listbox]').exists()).toBe(false)
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')).toHaveLength(1)
    wrapper.unmount()
  })

  it('prevents pointer focus loss and resets selection when suggestions change', async () => {
    matches()
    const wrapper = mount(LookupField, { props: { modelValue: 'project', target: 'projects', label: 'Find project' } })
    const input = wrapper.get('[data-testid^="lookup-"][role="combobox"]')
    await input.trigger('focus')
    await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBeDefined()
    await wrapper.setProps({ modelValue: 'different' })
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    await settle()
    const option = wrapper.get('[role=option]')
    expect(option.text()).toContain('https://example.org/first')
    const pointer = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
    option.element.dispatchEvent(pointer)
    expect(pointer.defaultPrevented).toBe(true)
    await option.trigger('click')
    expect(wrapper.emitted('choose')?.at(-1)?.[0]).toMatchObject({ project: { id: 1 } })
    wrapper.unmount()
  })

  it('shows loading then empty feedback and never selects absent options', async () => {
    let resolve!: (response: unknown) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise(done => { resolve = done })))
    const wrapper = mount(LookupField, { props: { modelValue: 'missing', target: 'projects', label: 'Find project' } })
    const input = wrapper.get('[data-testid^="lookup-"][role="combobox"]')
    await input.trigger('focus')
    expect(wrapper.find('[role=status]').exists()).toBe(false)
    await settle()
    expect(wrapper.get('[role=status]').text()).toBe('Finding matches…')
    for (const key of ['ArrowDown', 'ArrowUp', 'Enter', 'Tab']) await input.trigger('keydown', { key })
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    expect(wrapper.emitted('choose')).toBeUndefined()
    resolve({ ok: true, json: async () => ({ projects: [] }) })
    await flushPromises()
    expect(wrapper.get('[role=status]').text()).toBe('No matches. Try another term.')
    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role=status]').exists()).toBe(false)
    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.emitted('choose')).toBeUndefined()
    wrapper.unmount()
  })

  it('shows lookup errors and keeps late results dismissed until the user returns', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, json: async () => ({ error: 'Lookup unavailable' }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(LookupField, { props: { modelValue: 'failed', target: 'projects', label: 'Find project' } })
    const input = wrapper.get('[data-testid^="lookup-"][role="combobox"]')
    await input.trigger('focus')
    await settle()
    expect(wrapper.get('[role=status]').text()).toBe('Lookup unavailable')
    let resolve!: (response: unknown) => void
    fetch.mockImplementation(() => new Promise(done => { resolve = done }))
    await wrapper.setProps({ modelValue: 'retry' })
    await settle()
    await input.trigger('keydown', { key: 'Escape' })
    resolve({ ok: true, json: async () => ({ projects: [{ id: 1, name: 'Recovered' }] }) })
    await flushPromises()
    expect(wrapper.find('[role=listbox]').exists()).toBe(false)
    await input.trigger('focus')
    expect(wrapper.get('[role=option]').text()).toBe('Recovered')
    wrapper.unmount()
  })
})
