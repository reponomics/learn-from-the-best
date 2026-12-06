import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Answer } from '../types'
import ResponseCard from './ResponseCard.vue'
import ProjectCard from './ProjectCard.vue'

const attribution = '  Copyright © Example Author <author@example.org>\nShared under CC BY 3.0.  '
const row: Answer = {
  project_id: 42, project_name: 'Example', criterion: 'license', status: 'Met',
  track: 'metal', text: 'A supplied justification.', project_entry_attribution: attribution,
}
const triggerSelector = '[data-testid="response-attribution"]'
afterEach(() => vi.useRealTimers())

describe('response attribution', () => {
  it.each(['mouseenter', 'focus', 'click'])('reveals the exact upstream credit on %s, as text, and dismisses with Escape', async event => {
    vi.useFakeTimers()
    const wrapper = mount(ResponseCard, { props: { row }, attachTo: document.body, global: { stubs: { transition: false } } })
    try {
      const trigger = wrapper.get(triggerSelector)
      expect(trigger.text()).toBe('Attribution')
      expect(trigger.attributes('aria-description')).toBe(attribution)
      expect(wrapper.text()).not.toContain(attribution)
      await trigger.trigger(event)
      await vi.advanceTimersByTimeAsync(150); await flushPromises()
      const tooltip = document.getElementById(trigger.attributes('aria-describedby')!)!
      expect(tooltip.textContent).toBe(attribution)
      expect(tooltip.querySelector('author')).toBeNull()
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
      await flushPromises()
      expect(document.getElementById(tooltip.id)).toBe(tooltip)
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await vi.advanceTimersByTimeAsync(250); await flushPromises()
      expect(document.getElementById(tooltip.id)).toBeNull()
    } finally { wrapper.unmount() }
  })

  it.each([
    { text: '' }, { text: '  ' }, { project_entry_attribution: null },
    { project_entry_attribution: undefined }, { project_entry_attribution: '  ' },
  ])('omits the control when justification or attribution is absent: %j', overrides => {
    const wrapper = mount(ResponseCard, { props: { row: { ...row, ...overrides } } })
    expect(wrapper.find(triggerSelector).exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps an already hovered tooltip open when clicked', async () => {
    vi.useFakeTimers()
    const wrapper = mount(ResponseCard, { props: { row }, attachTo: document.body, global: { stubs: { transition: false } } })
    try {
      const trigger = wrapper.get(triggerSelector)
      await trigger.trigger('mouseenter')
      await vi.advanceTimersByTimeAsync(150); await flushPromises()
      const id = trigger.attributes('aria-describedby')!
      expect(document.getElementById(id)?.textContent).toBe(attribution)
      await trigger.trigger('click')
      await vi.advanceTimersByTimeAsync(250); await flushPromises()
      expect(document.getElementById(id)?.textContent).toBe(attribution)
    } finally { wrapper.unmount() }
  })

  it('removes only the introductory Please credit from the displayed attribution', async () => {
    const author = 'Example Author and the Best Practices badge contributors.'
    const wrapper = mount(ResponseCard, { props: { row: { ...row, project_entry_attribution: `Please credit ${author}` } } })
    expect(wrapper.get(triggerSelector).attributes('aria-description')).toBe(author)
    await wrapper.setProps({ row: { ...row, project_entry_attribution: 'Contributor asks: Please credit other authors.' } })
    expect(wrapper.get(triggerSelector).attributes('aria-description')).toBe('Contributor asks: Please credit other authors.')
    wrapper.unmount()
  })

  it('carries project attribution into condition evidence cards and preserves response-specific credit', () => {
    const evidence = [{ ...row, project_entry_attribution: undefined }, { ...row, project_entry_attribution: 'Another supplied credit' }]
    const project = { id: row.project_id, name: row.project_name, project_entry_attribution: attribution, evidence }
    const wrapper = mount(ProjectCard, { props: { project, conditions: [] } })
    expect(wrapper.findAll(triggerSelector).map(button => button.attributes('aria-description'))).toEqual([attribution, evidence[1]!.project_entry_attribution])
    wrapper.unmount()
  })
})
