import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { ElAutocomplete } from 'element-plus'
import LookupField from './LookupField.vue'
import { defineComponent } from 'vue'

enableAutoUnmount(afterEach)
beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); document.body.replaceChildren() })
async function settle() { await vi.advanceTimersByTimeAsync(160); await flushPromises() }
function host() { const node = document.createElement('div'); document.body.append(node); return node }
function matches() {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    projects: [{ id: 1, name: 'First', repo_url: 'https://example.org/first' }, { id: 2, name: 'Second' }],
  }) }))
}
function mountProject(modelValue = 'project') {
  return mount(LookupField, { attachTo: host(), props: { modelValue, target: 'projects', label: 'Find project' } })
}
function controlledList(input: Pick<DOMWrapper<Element>, 'attributes'>) {
  const list = document.getElementById(input.attributes('aria-controls') || '')
  expect(list).not.toBeNull()
  return new DOMWrapper(list!)
}

describe('lookup field interaction', () => {
  it('gives each lookup unique relationships and supports keyboard selection and dismissal', async () => {
    const criterion = { id: crypto.randomUUID(), description: 'A matching criterion' }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ criteria: [criterion] }) }))
    const wrapper = mount(defineComponent({
      components: { LookupField },
      template: '<div><LookupField model-value="query" target="criteria" label="First criterion" /><LookupField model-value="query" target="criteria" label="Second criterion" /></div>',
    }), { attachTo: host() })
    await flushPromises()
    const fields = wrapper.findAllComponents(LookupField)
    const input = fields[0]!.get<HTMLInputElement>('[data-testid="lookup-criteria"]')
    const second = fields[1]!.get<HTMLInputElement>('[data-testid="lookup-criteria"]')
    expect(input.attributes('id')).not.toBe(second.attributes('id'))
    expect(input.attributes('aria-controls')).not.toBe(second.attributes('aria-controls'))
    input.element.focus(); await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBe(controlledList(input).get('[role="option"]').attributes('id'))
    await input.trigger('keydown', { key: 'Enter' })
    expect(fields[0]!.emitted('choose')?.[0]?.[0]).toMatchObject({ criterion })
    expect(fields[0]!.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
    input.element.blur(); await settle()
    input.element.focus(); await settle()
    await input.trigger('keydown', { key: 'Escape' })
    expect(fields[0]!.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
  })

  it('exposes focus, emits edited terms, and dismisses when focus leaves', async () => {
    matches()
    const wrapper = mountProject()
    await flushPromises()
    wrapper.vm.focus()
    await settle()
    const input = wrapper.get<HTMLInputElement>('[data-testid="lookup-projects"]')
    expect(document.activeElement).toBe(input.element)
    expect(input.attributes('id')).toBeTruthy()
    expect(controlledList(input).attributes('role')).toBe('listbox')
    await input.setValue('another')
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual(['another'])
    input.element.blur()
    await settle()
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
  })

  it('selects the active returned suggestion with the keyboard and does not select an unmatched term', async () => {
    matches()
    const wrapper = mountProject()
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="lookup-projects"]')
    input.element.focus(); await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    const active = document.getElementById(input.attributes('aria-activedescendant') || '')
    expect(active?.textContent).toContain('Second')
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')?.at(-1)?.[0]).toMatchObject({ id: 2, label: 'Second', project: { id: 2 } })
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')).toHaveLength(1)
    wrapper.getComponent(ElAutocomplete).vm.$emit('select', { id: 'not-returned-by-the-api', label: 'Fabricated' })
    expect(wrapper.emitted('choose')).toHaveLength(1)
  })

  it('shows descriptions, resets active selection for a new query, and supports pointer selection', async () => {
    matches()
    const wrapper = mountProject()
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="lookup-projects"]')
    input.element.focus(); await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBeDefined()
    await wrapper.setProps({ modelValue: 'different' })
    await flushPromises()
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    await settle()
    const option = controlledList(input).get<HTMLInputElement>('[data-testid="lookup-projects-option-1"]')
    expect(option.text()).toContain('https://example.org/first')
    await option.trigger('click')
    expect(wrapper.emitted('choose')?.at(-1)?.[0]).toMatchObject({ project: { id: 1 } })
  })

  it('associates loading and empty feedback with the input and never selects absent options', async () => {
    let resolve!: (response: unknown) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise(done => { resolve = done })))
    const wrapper = mountProject('missing')
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="lookup-projects"]')
    input.element.focus(); await flushPromises()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('Finding matches…')
    expect(input.attributes('aria-describedby')).toBe(wrapper.get('[role="status"]').attributes('id'))
    for (const key of ['ArrowDown', 'ArrowUp', 'Enter']) await input.trigger('keydown', { key })
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    expect(wrapper.emitted('choose')).toBeUndefined()
    resolve({ ok: true, json: async () => ({ projects: [] }) })
    await flushPromises()
    expect(wrapper.get('[role="status"]').text()).toBe('No matches. Try another term.')
    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(input.attributes('aria-describedby')).toBeUndefined()
  })

  it('shows lookup errors and keeps late results dismissed until the user returns', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, json: async () => ({ error: 'Lookup unavailable' }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mountProject('failed')
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="lookup-projects"]')
    input.element.focus(); await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('Lookup unavailable')
    let resolve!: (response: unknown) => void
    fetch.mockImplementation(() => new Promise(done => { resolve = done }))
    await wrapper.setProps({ modelValue: 'retry' })
    await settle()
    await input.trigger('keydown', { key: 'Escape' })
    resolve({ ok: true, json: async () => ({ projects: [{ id: 1, name: 'Recovered' }] }) })
    await flushPromises()
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
    input.element.blur(); await settle()
    input.element.focus(); await settle()
    expect(controlledList(input).get('[role="option"]').text()).toBe('Recovered')
  })
})
