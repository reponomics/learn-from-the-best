import { afterEach, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import AnimatedDisclosure from './AnimatedDisclosure.vue'

afterEach(() => vi.unstubAllGlobals())

it('keeps native details semantics and reports each open state once', async () => {
  const wrapper = mount(AnimatedDisclosure, { props: { label: 'Read more' }, slots: { default: '<p>Full text</p>' } })
  const element = wrapper.get('details').element as HTMLDetailsElement
  expect(element.open).toBe(false)
  expect(wrapper.get('[data-testid="disclosure-toggle"]').text()).toBe('Read more')
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  expect(element.open).toBe(true)
  await wrapper.trigger('toggle')
  expect(wrapper.emitted('update:open')).toEqual([[true]])
  element.open = false
  await wrapper.trigger('toggle')
  expect(wrapper.emitted('update:open')).toEqual([[true], [false]])
  wrapper.unmount()
})

it('includes root padding and borders in animated heights and retains content until closing finishes', async () => {
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
  const wrapper = mount(AnimatedDisclosure, {
    attachTo: document.body,
    attrs: { style: 'padding-top: 16px; padding-bottom: 4px; border-top: 1px solid black' },
    slots: { summary: '<strong>Method</strong>', default: '<p>Full method</p>' },
  })
  const element = wrapper.get('details').element as HTMLDetailsElement
  Object.defineProperty(wrapper.get('[data-testid="disclosure-toggle"]').element, 'offsetHeight', { value: 24 })
  Object.defineProperty(wrapper.get('[data-testid="disclosure-content"]').element, 'offsetHeight', { value: 100 })
  const motions: { cancel: ReturnType<typeof vi.fn>; onfinish: (() => void) | null }[] = []
  const animate = vi.fn<Element['animate']>(() => {
    const motion = { cancel: vi.fn(), onfinish: null }
    motions.push(motion)
    return motion as unknown as Animation
  })
  element.animate = animate
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  expect(animate.mock.calls.at(-1)).toEqual([[{ height: '0px' }, { height: '145px' }], { duration: 180, easing: 'ease-out' }])
  await wrapper.trigger('toggle')
  expect(wrapper.emitted('update:open')).toEqual([[true]])
  motions.at(-1)!.onfinish!()
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  expect(animate.mock.calls.at(-1)).toEqual([[{ height: '0px' }, { height: '45px' }], { duration: 180, easing: 'ease-out' }])
  expect(element.open).toBe(true)
  motions.at(-1)!.onfinish!()
  expect(element.open).toBe(false)
  expect(element.style.overflow).toBe('')
  wrapper.unmount()
})

it('retargets an opening animation when asynchronous slot content grows', async () => {
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false })))
  const text = ref('Loading…')
  const wrapper = mount(defineComponent({
    components: { AnimatedDisclosure }, setup: () => ({ text }),
    template: '<AnimatedDisclosure label="Details"><p>{{ text }}</p></AnimatedDisclosure>',
  }))
  const element = wrapper.get('details').element as HTMLDetailsElement
  let contentHeight = 25
  Object.defineProperty(wrapper.get('[data-testid="disclosure-content"]').element, 'offsetHeight', { get: () => contentHeight })
  const motions: { cancel: ReturnType<typeof vi.fn>; onfinish: (() => void) | null }[] = []
  const animate = vi.fn<Element['animate']>(() => {
    const motion = { cancel: vi.fn(), onfinish: null }; motions.push(motion)
    return motion as unknown as Animation
  })
  element.animate = animate
  await wrapper.get('[data-testid="disclosure-toggle"]').trigger('click')
  const initial = motions.at(-1)!
  contentHeight = 200
  text.value = 'The full content has arrived.'
  await nextTick()
  expect(initial.cancel).toHaveBeenCalledOnce()
  expect(animate.mock.calls.at(-1)?.[0]).toEqual([{ height: '0px' }, { height: '200px' }])
  wrapper.unmount()
  expect(motions.at(-1)!.cancel).toHaveBeenCalledOnce()
})

it('settles rapid clicks in the latest requested state', async () => {
  const wrapper = mount(AnimatedDisclosure, { props: { label: 'Details' } })
  const summary = wrapper.get('[data-testid="disclosure-toggle"]').element as HTMLElement
  summary.click()
  summary.click()
  await nextTick()
  expect((wrapper.element as HTMLDetailsElement).open).toBe(false)
  expect(wrapper.emitted('update:open')).toEqual([[true], [false]])
  wrapper.unmount()
})

it('opens and closes immediately when animation is disabled', async () => {
  const wrapper = mount(AnimatedDisclosure, { props: { label: 'Advanced filters', animated: false } })
  const element = wrapper.get('details').element as HTMLDetailsElement
  const summary = wrapper.get('summary').element as HTMLElement
  const animate = vi.fn<Element['animate']>()
  element.animate = animate
  summary.click()
  expect(element.open).toBe(true)
  summary.click()
  expect(element.open).toBe(false)
  await nextTick()
  expect(animate).not.toHaveBeenCalled()
  expect(element.style.overflow).toBe('')
  expect(wrapper.emitted('update:open')).toEqual([[true], [false]])
  wrapper.unmount()
})

it('exposes summary focus and preserves native toggle state for immediate disclosures', async () => {
  const wrapper = mount(AnimatedDisclosure, {
    attachTo: document.body,
    props: { label: 'Advanced filters', animated: false },
    slots: { summary: '<span>Advanced filters</span>' },
  })
  const element = wrapper.get('details').element as HTMLDetailsElement
  wrapper.vm.focus()
  expect(document.activeElement).toBe(wrapper.get('summary').element)
  // jsdom does not implement summary keyboard activation; exercise its native
  // toggle event contract without introducing a separate keyboard handler.
  element.open = true
  await wrapper.trigger('toggle')
  await wrapper.trigger('toggle')
  element.open = false
  await wrapper.trigger('toggle')
  expect(wrapper.emitted('update:open')).toEqual([[true], [false]])
  wrapper.unmount()
})
