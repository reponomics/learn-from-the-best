import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DataProvenance from './DataProvenance.vue'
import { timestampLabel, timestampValue } from '../provenance'

describe('data provenance', () => {
  it('separates analysis from retrieval and renders timezone-qualified timestamps in UTC', async () => {
    const wrapper = mount(DataProvenance, { props: { timing: {
      acquisition_started_at: '2026-12-02T00:30:00+02:00',
      acquisition_completed_at: '2026-12-02T00:45:12+02:00',
      analysis_completed_at: '2026-12-03T11:05:30Z',
    } } })
    expect(wrapper.get('[data-testid="disclosure-toggle"]').element.tagName).toBe('SUMMARY')
    expect(wrapper.get('details').attributes('open')).toBeUndefined()
    for (const [id, label, datetime] of [
      ['analysis-time', '3 Dec 2026, 11:05 UTC', '2026-12-03T11:05:30.000Z'],
      ['retrieval-start', '1 Dec 2026, 22:30:00 UTC', '2026-12-01T22:30:00.000Z'],
      ['retrieval-end', '1 Dec 2026, 22:45:12 UTC', '2026-12-01T22:45:12.000Z'],
    ]) {
      const time = wrapper.get(`[data-testid="${id}"]`).get('time')
      expect(time.text()).toBe(label)
      expect(time.attributes('datetime')).toBe(datetime)
    }
    await wrapper.setProps({ timing: { analysis_completed_at: '2026-12-04T10:00:00Z' } })
    expect(wrapper.get('[data-testid="analysis-time"]').get('time').text()).toBe('4 Dec 2026, 10:00 UTC')
    for (const id of ['retrieval-start', 'retrieval-end']) expect(wrapper.get(`[data-testid="${id}"]`).find('time').exists()).toBe(false)
  })

  it('uses legacy completion only for retrieval, never to invent an analysis or start time', () => {
    const wrapper = mount(DataProvenance, { props: { timing: { acquired_at: '2026-12-01T04:18:33Z' } } })
    expect(wrapper.get('[data-testid="retrieval-end"]').text()).toBe('1 Dec 2026, 04:18:33 UTC')
    for (const id of ['analysis-time', 'retrieval-start']) expect(wrapper.get(`[data-testid="${id}"]`).find('time').exists()).toBe(false)
  })

  it('can show only retrieval and never interprets dates without a timezone', () => {
    const wrapper = mount(DataProvenance, { props: { analysis: false, timing: { acquisition_started_at: '2026-12-01T04:00:00', acquisition_completed_at: 'invalid' } } })
    expect(wrapper.get('dl').attributes('aria-label')).toBe('Data retrieval times')
    expect(wrapper.find('[data-testid="analysis-time"]').exists()).toBe(false)
    expect(wrapper.find('time').exists()).toBe(false)
    expect(timestampLabel(undefined)).toBe('Not recorded')
    expect(timestampValue('invalidZ')).toBeUndefined()
    expect(timestampLabel('invalidZ')).toBe('Not recorded')
  })
})
