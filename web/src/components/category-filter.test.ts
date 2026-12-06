import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ElOption, ElOptionGroup, ElSelect } from 'element-plus'
import CategoryFilter from './CategoryFilter.vue'

const categories = [
  { id: 'metal:Basics', label: 'Basics', track: 'metal' },
  { id: 'baseline:Access Control', label: 'Access Control', track: 'baseline' },
]
function respond(data: unknown = { categories }) { return { ok: true, json: async () => data } }
let wrappers: ReturnType<typeof mount>[] = []
beforeEach(() => { wrappers = [] })
afterEach(() => {
  wrappers.forEach(wrapper => wrapper.unmount())
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})
function render(modelValue: string[] = []) {
  const wrapper = mount(CategoryFilter, { attachTo: document.body, props: { modelValue } })
  wrappers.push(wrapper)
  return wrapper
}

describe('criterion categories', () => {
  it('loads grouped categories and adds or removes selections without losing the others', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond()))
    const wrapper = render()
    const select = wrapper.getComponent(ElSelect)
    expect(select.props('disabled')).toBe(true)
    await flushPromises()
    expect(fetch).toHaveBeenCalledWith('/api/categories', expect.objectContaining({ signal: expect.any(AbortSignal) }))
    expect(wrapper.findAllComponents(ElOptionGroup).map(group => group.props('label'))).toEqual(['Metal', 'Baseline'])
    expect(select.get('[role="combobox"]').attributes('aria-label')).toBe('Category')
    await select.get('[role="combobox"]').trigger('keydown', { key: 'ArrowDown', code: 'ArrowDown' })
    await flushPromises()
    async function choose(id: string) {
      const option = wrapper.findAllComponents(ElOption).find(option => option.props('value') === id)!
      await option.trigger('click')
      const selection = wrapper.emitted('update:modelValue')!.at(-1)![0] as string[]
      await wrapper.setProps({ modelValue: selection })
      return selection
    }
    expect(await choose(categories[0]!.id)).toEqual([categories[0]!.id])
    expect(await choose(categories[1]!.id)).toEqual(categories.map(category => category.id))
    expect(await choose(categories[0]!.id)).toEqual([categories[1]!.id])
    expect(await choose(categories[1]!.id)).toEqual([])
  })

  it('shows a recoverable load failure and retries without discarding selected categories', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new Error('Catalog unavailable')).mockResolvedValueOnce(respond()))
    const wrapper = render([categories[0]!.id])
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Catalog unavailable')
    expect(wrapper.getComponent(ElSelect).props('disabled')).toBe(true)
    await wrapper.get('[data-testid="categories-retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[role=alert]').exists()).toBe(false)
    expect(wrapper.getComponent(ElSelect).props('disabled')).toBe(false)
    expect(wrapper.props('modelValue')).toEqual(['metal:Basics'])
  })

  it('cancels pending loading when the tab is closed', async () => {
    let reject!: (error: Error) => void
    vi.stubGlobal('fetch', vi.fn(() => new Promise((_resolve, fail) => { reject = fail })))
    const wrapper = render()
    const signal = vi.mocked(fetch).mock.calls[0]![1]?.signal
    wrapper.unmount()
    wrappers = []
    expect(signal?.aborted).toBe(true)
    reject(new Error('Aborted'))
    await flushPromises()
  })

  it('accepts an empty category catalog', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond({})))
    const wrapper = render()
    await flushPromises()
    expect(wrapper.findAllComponents(ElOption)).toHaveLength(0)
  })
})
