import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import SearchBar from './SearchBar.vue'

const global = {
  plugins: [[PrimeVue, { unstyled: true }]] as never[],
  stubs: { Drawer: { props: ['visible'], template: '<aside v-if="visible"><slot /><slot name="footer" /></aside>' } },
}
beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })
async function settle() { await vi.advanceTimersByTimeAsync(160); await flushPromises() }

describe('single search field', () => {
  it('supports arrow-key project selection and closes suggestions with Escape', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ projects: [{ id: 234, name: 'VLC', repo_url: 'https://example.org/vlc' }] }) }))
    const wrapper = mount(SearchBar, { props: { modelValue: 'vlc', target: 'projects' }, global })
    await settle()
    expect(wrapper.findAll('input[type="search"]')).toHaveLength(1)
    expect(wrapper.find('[role="tab"]').exists()).toBe(false)
    expect(wrapper.findAll('[role="combobox"]')).toHaveLength(1)
    const input = wrapper.get('[data-testid="response-search"]')
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBe(wrapper.get('[role="option"][aria-selected="true"]').attributes('id'))
    await input.trigger('keydown', { key: 'ArrowUp' })
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')?.[0]?.[0]).toMatchObject({ project: { id: 234, name: 'VLC' } })
    expect(wrapper.find('[role="listbox"]').exists()).toBe(false)
    await input.trigger('focus')
    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role="listbox"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it.each(['Escape', 'focusout'])('keeps late suggestions dismissed after %s and reopens on user input', async dismissal => {
    let resolveLookup!: (value: unknown) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise(resolve => { resolveLookup = resolve })))
    const wrapper = mount(SearchBar, { props: { modelValue: 'vlc', target: 'projects' }, global })
    const input = wrapper.get('[data-testid="response-search"]')
    await input.trigger('focus')
    await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('Finding matches…')
    if (dismissal === 'Escape') await input.trigger('keydown', { key: 'Escape' })
    else await wrapper.get('[data-testid="search-control"]').trigger('focusout', { relatedTarget: null })
    resolveLookup({ ok: true, json: async () => ({ projects: [{ id: 234, name: 'VLC' }] }) })
    await flushPromises()
    expect(wrapper.find('[role="listbox"]').exists()).toBe(false)
    expect(input.attributes('aria-expanded')).toBe('false')
    await input.trigger('focus')
    expect(wrapper.get('[role="option"]').text()).toBe('VLC')
    await input.trigger('keydown', { key: 'Escape' })
    await input.trigger('input')
    expect(wrapper.get('[role="option"]').text()).toBe('VLC')
    wrapper.unmount()
  })

  it('distinguishes empty completed lookups from idle input and never selects a nonexistent option', async () => {
    let resolveLookup!: (value: unknown) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise(resolve => { resolveLookup = resolve })))
    const wrapper = mount(SearchBar, { props: { modelValue: 'unknown', target: 'projects' }, global })
    const input = wrapper.get('[data-testid="response-search"]')
    await input.trigger('focus')
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('Finding matches…')
    resolveLookup({ ok: true, json: async () => ({ projects: [] }) })
    await flushPromises()
    expect(wrapper.get('[role="status"]').text()).toBe('No matching projects. Try another term.')
    for (const key of ['ArrowDown', 'ArrowUp']) {
      await input.trigger('keydown', { key })
      expect(input.attributes('aria-activedescendant')).toBeUndefined()
    }
    await wrapper.setProps({ modelValue: 'a' })
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('scrolls the keyboard-active suggestion into view', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ projects: Array.from({ length: 8 }, (_, id) => ({ id, name: `Project ${id}` })) }) }))
    const wrapper = mount(SearchBar, { props: { modelValue: 'project', target: 'projects' }, global })
    const input = wrapper.get('[data-testid="response-search"]')
    await input.trigger('focus')
    await settle()
    const scrolls = wrapper.findAll('[role="option"]').map(option => {
      const scroll = vi.fn()
      option.element.scrollIntoView = scroll
      return scroll
    })
    for (let index = 0; index < scrolls.length; index++) await input.trigger('keydown', { key: 'ArrowDown' })
    await flushPromises()
    expect(input.attributes('aria-activedescendant')).toBe(wrapper.findAll('[role="option"]').at(-1)!.attributes('id'))
    expect(scrolls.at(-1)).toHaveBeenCalledWith({ block: 'nearest' })
    await input.trigger('keydown', { key: 'ArrowUp' })
    await flushPromises()
    expect(input.attributes('aria-activedescendant')).toBe(wrapper.findAll('[role="option"]').at(-2)!.attributes('id'))
    expect(scrolls.at(-2)).toHaveBeenCalledWith({ block: 'nearest' })
    wrapper.unmount()
  })

  it('dismisses suggestions when disabled and allows focus again when re-enabled', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ projects: [{ id: 234, name: 'VLC' }] }) }))
    const wrapper = mount(SearchBar, { props: { modelValue: 'vlc', target: 'projects' }, global })
    const input = wrapper.get('[data-testid="response-search"]')
    await input.trigger('focus')
    await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(wrapper.find('[role=listbox]').exists()).toBe(true)
    await wrapper.setProps({ disabled: true })
    expect(input.element).toHaveProperty('disabled', true)
    expect(wrapper.find('[role=listbox]').exists()).toBe(false)
    expect(input.attributes('aria-activedescendant')).toBeUndefined()
    await wrapper.setProps({ disabled: false })
    expect(input.element).toHaveProperty('disabled', false)
    await input.trigger('focus')
    expect(wrapper.find('[role=listbox]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('emits typed response text and submit', async () => {
    const wrapper = mount(SearchBar, { props: { modelValue: '', target: 'responses' }, global })
    await wrapper.get('[data-testid="response-search"]').setValue('sanitizer')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['sanitizer'])
    await wrapper.get('[data-testid="response-search"]').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('submit')).toHaveLength(1)
    wrapper.unmount()
  })

  it('does not steal restored modal focus when the result mode changes programmatically', async () => {
    const host = document.createElement('div')
    document.body.append(host)
    const trigger = document.createElement('button')
    host.append(trigger)
    const wrapper = mount(SearchBar, { attachTo: host, props: { modelValue: '', target: 'responses' }, global })
    trigger.focus()
    await wrapper.setProps({ target: 'projects' })
    await flushPromises()
    expect(document.activeElement).toBe(trigger)
    wrapper.unmount(); host.remove()
  })

  it('surfaces lookup failures and permits mouse suggestion selection', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, json: async () => ({ error: 'Lookup unavailable' }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(SearchBar, { props: { modelValue: 'python', target: 'languages' }, global })
    await settle()
    await wrapper.get('[data-testid="response-search"]').trigger('focus')
    expect(wrapper.get('[role="status"]').text()).toContain('Lookup unavailable')
    fetch.mockResolvedValue({ ok: true, json: async () => ({ languages: [{ id: 'rust', label: 'Rust', count: 100 }] }) })
    await wrapper.setProps({ modelValue: 'rust' })
    await settle()
    await wrapper.get('[role="option"]').trigger('click')
    expect(wrapper.emitted('choose')?.[0]?.[0]).toMatchObject({ language: { id: 'rust' } })
    wrapper.unmount()
  })
})

describe('search focus and pointer behavior', () => {
  it('supports explicit focus and retains suggestions while focus stays inside the control', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ projects: [{ id: 1, name: 'Example' }] }) }))
    const host = document.createElement('div')
    document.body.append(host)
    const wrapper = mount(SearchBar, { attachTo: host, props: { modelValue: 'example', target: 'projects' }, global })
    wrapper.vm.focus()
    await settle()
    const input = wrapper.get('[data-testid="response-search"]')
    expect(document.activeElement).toBe(input.element)
    await wrapper.get('[data-testid="search-control"]').trigger('focusout', { relatedTarget: input.element })
    expect(wrapper.find('[role=listbox]').exists()).toBe(true)
    await input.trigger('keydown', { key: 'Tab' })
    expect(wrapper.emitted('submit')).toBeUndefined()
    const option = wrapper.get('[role=option]')
    const pointer = new MouseEvent('mousedown', { bubbles: true, cancelable: true })
    option.element.dispatchEvent(pointer)
    expect(pointer.defaultPrevented).toBe(true)
    await option.trigger('click')
    expect(wrapper.emitted('choose')?.at(-1)?.[0]).toMatchObject({ project: { id: 1 } })
    wrapper.unmount(); host.remove()
  })

  it('labels empty criterion lookups and submits without choosing stale options', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ criteria: [] }) }))
    const wrapper = mount(SearchBar, { props: { modelValue: 'missing', target: 'criteria' }, global })
    await wrapper.get('[data-testid="response-search"]').trigger('focus')
    await settle()
    expect(wrapper.get('[role=status]').text()).toBe('No matching criteria. Try another term.')
    await wrapper.get('[data-testid="response-search"]').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('submit')).toHaveLength(1)
    expect(wrapper.emitted('choose')).toBeUndefined()
    expect(wrapper.find('[role=status]').exists()).toBe(false)
    wrapper.unmount()
  })
})
