import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import CriterionDetails from './CriterionDetails.vue'

afterEach(() => vi.unstubAllGlobals())

it('uses formatted reference fields for functional links while retaining the plain-text fallback', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [{
    level: 'passing', description: 'Plain fallback', details: 'Tool (https://example.org)',
    description_html: 'Read <a href="https://www.bestpractices.dev/en/criteria#test_policy">policy</a>.',
    details_html: '<ul><li>Use <a href="https://example.org">Tool</a> with <code>make test</code>.</li></ul>',
  }] }) }))
  const wrapper = mount(CriterionDetails, { props: { criterion: 'test' } })
  const details = wrapper.get('[data-testid="criterion-details"]')
  ;(details.element as HTMLDetailsElement).open = true
  await details.trigger('toggle')
  await flushPromises()
  const description = wrapper.get('[data-testid="criterion-description"]').element
  const guidance = wrapper.get('[data-testid="criterion-guidance"]').element
  // These assertions verify the new HTML rendering contract, not fixed catalog copy.
  expect(description.querySelector('a')?.href).toBe('https://www.bestpractices.dev/en/criteria#test_policy')
  expect(guidance.querySelector('a')?.href).toBe('https://example.org/')
  expect(guidance.querySelectorAll('li')).toHaveLength(1)
  expect(guidance.querySelector('code')).not.toBeNull()
  wrapper.unmount()
})

it('limits wording and guidance to the requested badge level without re-fetching', async () => {
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [
    { level: 'silver', description: 'Silver wording', details: 'Silver guidance' },
    { level: 'gold', description: 'Gold wording', details: 'Gold guidance' },
  ] }) })
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount(CriterionDetails, { props: { criterion: 'bus_factor', level: 'silver' } })
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('Silver wording')
  expect(wrapper.text()).toContain('Silver guidance')
  expect(wrapper.text()).not.toContain('Gold wording')
  await wrapper.setProps({ level: 'gold' })
  expect(wrapper.text()).toContain('Gold guidance')
  expect(wrapper.text()).not.toContain('Silver wording')
  expect(fetch).toHaveBeenCalledOnce()
  await wrapper.setProps({ level: undefined })
  expect(wrapper.findAll('[data-testid="criterion-variant"]')).toHaveLength(2)
  wrapper.unmount()
})
