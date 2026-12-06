import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import type { App as VueApp } from 'vue'

type MountedRoot = HTMLElement & { __vue_app__?: VueApp }

beforeEach(() => {
  vi.useFakeTimers()
  vi.resetModules()
  document.body.innerHTML = '<div id="app"></div>'
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  vi.stubGlobal('fetch', vi.fn(async (address: string) => {
    const url = new URL(address, 'https://example.test')
    const value = url.pathname === '/api/dataset' ? { acquisition_completed_at: '2026-12-02T00:00:00Z' }
      : url.pathname === '/api/count' ? { total: 0, projects_total: 0 }
        : { rows: [], has_more: false, next_after: 0, query_ms: 1 }
    return { ok: true, json: async () => value }
  }))
})

afterEach(() => {
  document.querySelector<MountedRoot>('#app')?.__vue_app__?.unmount()
  document.body.innerHTML = ''
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('boots the explorer into the page with working Element Plus controls and search requests', async () => {
  await import('./main')
  await vi.advanceTimersByTimeAsync(180)
  await flushPromises()
  const root = document.querySelector<MountedRoot>('#app')!
  expect(root.hasAttribute('data-v-app')).toBe(true)
  expect(root.querySelector('[data-testid="app-title"]')?.textContent?.trim()).toBeTruthy()
  expect(root.textContent).toContain('Data retrieved 2 Dec 2026, 00:00:00 UTC')
  expect(root.querySelector('[data-testid="results-empty"]')).not.toBeNull()

  const input = root.querySelector<HTMLInputElement>('[data-testid="response-search"]')!
  input.value = 'sanitizer'
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await vi.advanceTimersByTimeAsync(180)
  await flushPromises()
  expect(vi.mocked(fetch).mock.calls.some(([address]) => String(address).includes('q=sanitizer'))).toBe(true)

  const reset = root.querySelector<HTMLButtonElement>('[data-testid="results-reset"]')!
  reset.click()
  await vi.advanceTimersByTimeAsync(180)
  await flushPromises()
  expect(input.value).toBe('')
  expect(root.querySelector('[data-testid="results-heading"]')?.textContent).toBe('0 responses | 0 projects')
}, 10_000) // Includes the cold import of the complete application.
