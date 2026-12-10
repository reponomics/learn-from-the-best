import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import CriterionDetails from './CriterionDetails.vue'
import CriterionRules from './CriterionRules.vue'
import { criterionDescription } from '../criterion-rules'

afterEach(() => vi.unstubAllGlobals())

it('uses formatted reference fields for functional links while retaining the plain-text fallback', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [{
    level: 'passing', description: 'Plain fallback', details: 'Tool (https://example.org)', met_url_required: true,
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
  expect(description.textContent).toBe('Read policy. (URL required)')
  expect(description.querySelector('a')?.href).toBe('https://www.bestpractices.dev/en/criteria#test_policy')
  expect(guidance.querySelector('a')?.href).toBe('https://example.org/')
  expect(guidance.querySelectorAll('li')).toHaveLength(1)
  expect(guidance.querySelector('code')).not.toBeNull()
  wrapper.unmount()
})

it('limits wording and guidance to the requested badge level without re-fetching', async () => {
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ variants: [
    { level: 'silver', description: 'Silver wording', details: 'Silver guidance', requirement: 'SHOULD', na_allowed: true, na_justification_required: true, met_justification_required: false, met_url_required: false },
    { level: 'gold', description: 'Gold wording', details: 'Gold guidance', requirement: 'MUST', na_allowed: false, na_justification_required: false, met_justification_required: true, met_url_required: true },
  ] }) })
  vi.stubGlobal('fetch', fetch)
  const wrapper = mount(CriterionDetails, { props: { criterion: 'bus_factor', level: 'silver' } })
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('Silver wording')
  expect(wrapper.text()).not.toContain('(URL required)')
  expect(wrapper.text()).toContain('Silver guidance')
  expect(wrapper.text()).not.toContain('Gold wording')
  expect(wrapper.findAll('.el-tag').map(tag => tag.text())).toEqual(['SHOULD', 'N/A justification'])
  await wrapper.setProps({ level: 'gold' })
  expect(wrapper.text()).toContain('Gold wording (URL required)')
  expect(wrapper.text()).toContain('Gold guidance')
  expect(wrapper.text()).not.toContain('Silver wording')
  expect(wrapper.findAll('.el-tag').map(tag => tag.text())).toEqual(['MUST', 'URL for Met'])
  expect(fetch).toHaveBeenCalledOnce()
  await wrapper.setProps({ level: undefined })
  expect(wrapper.findAll('[data-testid="criterion-variant"]')).toHaveLength(2)
  wrapper.unmount()
})

it('omits default and absent flags while preserving the requirement level', async () => {
  const wrapper = mount(CriterionRules, { props: { rules: { requirement: 'SUGGESTED', na_allowed: false } } })
  expect(wrapper.findAll('.el-tag').map(tag => tag.text())).toEqual(['SUGGESTED'])
  await wrapper.setProps({ rules: { requirement: 'MUST', na_allowed: true, met_justification_required: true } })
  expect(wrapper.findAll('.el-tag').map(tag => tag.text())).toEqual(['MUST', 'N/A allowed', 'Met justification'])
  await wrapper.setProps({ rules: { na_allowed: true, na_justification_required: true, met_justification_required: true, met_url_required: true } })
  expect(wrapper.findAll('.el-tag').map(tag => tag.text())).toEqual(['N/A justification', 'URL for Met'])
  expect(wrapper.findAll('li').map(tag => tag.attributes('aria-label'))).toEqual(['N/A is allowed and requires a justification.', 'A Met answer requires a justification containing a URL.'])
  wrapper.unmount()
  const unavailable = mount(CriterionRules, { props: { rules: {} } })
  expect(unavailable.find('[data-testid="criterion-rules"]').exists()).toBe(false)
  unavailable.unmount()
})

it('adds the URL notice only when required and never duplicates an existing notice', () => {
  expect(criterionDescription('Provide evidence.', { met_url_required: true })).toBe('Provide evidence. (URL required)')
  expect(criterionDescription('Provide evidence. (URL required)', { met_url_required: true })).toBe('Provide evidence. (URL required)')
  expect(criterionDescription('<p>Provide evidence. (URL required)</p>', { met_url_required: true })).toBe('<p>Provide evidence. (URL required)</p>')
  expect(criterionDescription('Provide evidence.', { met_url_required: false })).toBe('Provide evidence.')
  expect(criterionDescription('Provide evidence.')).toBe('Provide evidence.')
})
