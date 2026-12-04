import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import CategoryFilter from './CategoryFilter.vue'

const categories = [
  { id: 'metal:Basics', label: 'Basics', track: 'metal' },
  { id: 'baseline:Access Control', label: 'Access Control', track: 'baseline' },
]
function respond(data: unknown = { categories }) { return { ok: true, json: async () => data } }
afterEach(() => vi.unstubAllGlobals())

describe('criterion categories', () => {
  it('loads catalog categories, groups both series and selects a union', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond()))
    const wrapper = mount(CategoryFilter, { props: { modelValue: [] } })
    expect(wrapper.get('[data-testid="filter-category"]').attributes('disabled')).toBeDefined()
    await flushPromises()
    expect(fetch).toHaveBeenCalledWith('/api/categories', expect.objectContaining({ signal: expect.any(AbortSignal) }))
    expect(wrapper.findAll('optgroup').map(group => group.attributes('label'))).toEqual(['Metal', 'Baseline'])
    await wrapper.get('[data-testid="filter-category"]').setValue('metal:Basics')
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([['metal:Basics']])
    await wrapper.setProps({ modelValue: ['metal:Basics'] })
    expect(wrapper.get('option[value="metal:Basics"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="filter-category"]').element).toHaveProperty('value', '')
    await wrapper.get('[data-testid="filter-category"]').setValue('baseline:Access Control')
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([['metal:Basics', 'baseline:Access Control']])
    await wrapper.setProps({ modelValue: ['metal:Basics', 'baseline:Access Control'] })
    const count = wrapper.emitted('update:modelValue')?.length
    await wrapper.get('[data-testid="filter-category"]').setValue('')
    expect(wrapper.emitted('update:modelValue')).toHaveLength(count!)
    wrapper.unmount()
  })

  it('shows a recoverable load failure and retries without discarding selected categories', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new Error('Catalog unavailable')).mockResolvedValueOnce(respond()))
    const wrapper = mount(CategoryFilter, { props: { modelValue: ['metal:Basics'] } })
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Catalog unavailable')
    expect(wrapper.get('[data-testid="filter-category"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="categories-retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[role=alert]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="filter-category"]').attributes('disabled')).toBeUndefined()
    expect(wrapper.props('modelValue')).toEqual(['metal:Basics'])
    wrapper.unmount()
  })

  it('cancels pending loading when the tab is closed', async () => {
    let reject!: (error: Error) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise((_resolve, fail) => { reject = fail })))
    const wrapper = mount(CategoryFilter, { props: { modelValue: [] } })
    const signal = vi.mocked(fetch).mock.calls[0]![1]?.signal
    wrapper.unmount()
    expect(signal?.aborted).toBe(true)
    reject(new Error('Aborted'))
    await flushPromises()
  })

  it('accepts an empty category catalog', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond({})))
    const wrapper = mount(CategoryFilter, { props: { modelValue: [] } })
    await flushPromises()
    expect(wrapper.findAll('option')).toHaveLength(1)
    wrapper.unmount()
  })
})
