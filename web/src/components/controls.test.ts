import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import SearchBar from './SearchBar.vue'

enableAutoUnmount(afterEach)
beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); document.body.replaceChildren() })
async function settle() { await vi.advanceTimersByTimeAsync(160); await flushPromises() }
function host() { const node = document.createElement('div'); document.body.append(node); return node }
function projects() {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ projects: [{ id: 234, name: 'VLC' }] }) }))
}
function options(input: Pick<DOMWrapper<Element>, 'attributes'>) { return new DOMWrapper(document.getElementById(input.attributes('aria-controls')!)!) }

describe('single search field', () => {
  it('emits typed response text and submit without requesting suggestions', async () => {
    const fetch = vi.fn(); vi.stubGlobal('fetch', fetch)
    const wrapper = mount(SearchBar, { props: { modelValue: '', target: 'responses' } })
    const input = wrapper.get('[data-testid="response-search"]')
    await input.setValue('sanitizer')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['sanitizer'])
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('submit')).toHaveLength(1)
    expect(fetch).not.toHaveBeenCalled()
  })

  it('uses the shared lookup for keyboard project selection without also submitting', async () => {
    projects()
    const wrapper = mount(SearchBar, { attachTo: host(), props: { modelValue: 'vlc', target: 'projects' } })
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="response-search"]')
    input.element.focus(); await settle()
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(input.attributes('aria-activedescendant')).toBe(options(input).get('[role="option"]').attributes('id'))
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('choose')?.[0]?.[0]).toMatchObject({ project: { id: 234, name: 'VLC' } })
    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
  })

  it.each(['Escape', 'blur'])('keeps late suggestions dismissed after %s', async dismissal => {
    let resolve!: (value: unknown) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise(done => { resolve = done })))
    const wrapper = mount(SearchBar, { attachTo: host(), props: { modelValue: 'vlc', target: 'projects' } })
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="response-search"]')
    input.element.focus(); await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('Finding matches…')
    if (dismissal === 'Escape') await input.trigger('keydown', { key: 'Escape' })
    else input.element.blur()
    resolve({ ok: true, json: async () => ({ projects: [{ id: 234, name: 'VLC' }] }) })
    await settle()
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    input.element.blur(); await flushPromises(); input.element.focus(); await settle()
    expect(options(input).get('[role="option"]').text()).toBe('VLC')
  })

  it('submits an unmatched term and dismisses its empty-state message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ criteria: [] }) }))
    const wrapper = mount(SearchBar, { attachTo: host(), props: { modelValue: 'missing', target: 'criteria' } })
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="response-search"]')
    input.element.focus(); await settle()
    expect(wrapper.get('[role="status"]').text()).toBe('No matching criteria. Try another term.')
    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('submit')).toHaveLength(1)
    expect(wrapper.emitted('choose')).toBeUndefined()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  it('dismisses lookup suggestions when disabled and exposes focus when re-enabled', async () => {
    projects()
    const wrapper = mount(SearchBar, { attachTo: host(), props: { modelValue: 'vlc', target: 'projects' } })
    await flushPromises(); wrapper.vm.focus(); await settle()
    const input = wrapper.get<HTMLInputElement>('[data-testid="response-search"]')
    expect(document.activeElement).toBe(input.element)
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('true')
    await wrapper.setProps({ disabled: true })
    expect(input.element.disabled).toBe(true)
    expect(wrapper.get('[role="combobox"]').attributes('aria-expanded')).toBe('false')
    await wrapper.setProps({ disabled: false })
    expect(input.element.disabled).toBe(false)
  })

  it('does not steal focus on a programmatic target change and can explicitly focus response search', async () => {
    const node = host(), trigger = document.createElement('button'); node.append(trigger)
    const wrapper = mount(SearchBar, { attachTo: node, props: { modelValue: '', target: 'responses' } })
    trigger.focus()
    await wrapper.setProps({ target: 'projects' }); await flushPromises()
    expect(document.activeElement).toBe(trigger)
    await wrapper.setProps({ target: 'responses' }); await flushPromises()
    wrapper.vm.focus(); await flushPromises()
    expect(document.activeElement).toBe(wrapper.get('[data-testid="response-search"]').element)
  })

  it('surfaces lookup failures and permits pointer selection after editing', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, json: async () => ({ error: 'Lookup unavailable' }) })
    vi.stubGlobal('fetch', fetch)
    const wrapper = mount(SearchBar, { attachTo: host(), props: { modelValue: 'python', target: 'languages' } })
    await flushPromises()
    const input = wrapper.get<HTMLInputElement>('[data-testid="response-search"]')
    input.element.focus(); await settle()
    expect(wrapper.get('[role="status"]').text()).toContain('Lookup unavailable')
    fetch.mockResolvedValue({ ok: true, json: async () => ({ languages: [{ id: 'rust', label: 'Rust', count: 100 }] }) })
    await wrapper.setProps({ modelValue: 'rust' }); await settle()
    await options(input).get('[role="option"]').trigger('click')
    expect(wrapper.emitted('choose')?.[0]?.[0]).toMatchObject({ language: { id: 'rust' } })
  })
})
