import { afterEach, describe, expect, it, vi } from 'vitest'
import { request } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('JSON request boundary', () => {
  it('returns data and propagates abort signals to fetch', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ total: 123 }) })
    vi.stubGlobal('fetch', fetch)
    const controller = new AbortController()
    expect(await request('/api/count?q=test', controller.signal)).toEqual({ total: 123 })
    expect(fetch).toHaveBeenCalledWith('/api/count?q=test', { signal: controller.signal })
  })
  it('surfaces the server error for unsuccessful responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => ({ error: 'Another count is running.' }) }))
    await expect(request('/api/count')).rejects.toThrow('Another count is running.')
  })
  it.each([null, 123, [], { error: 123 }, { error: '' }])('handles an unexpected error body: %j', async body => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 502, json: async () => body }))
    await expect(request('/api/search')).rejects.toThrow('Request failed (502).')
  })
  it('provides a status fallback and does not swallow malformed JSON or network errors', async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, status: 500, json: async () => ({}) })
      .mockResolvedValueOnce({ ok: true, json: async () => { throw new SyntaxError('Invalid JSON') } })
      .mockRejectedValueOnce(new TypeError('Offline'))
    vi.stubGlobal('fetch', fetch)
    await expect(request('/api/search')).rejects.toThrow('Request failed (500).')
    await expect(request('/api/search')).rejects.toThrow('Invalid JSON')
    await expect(request('/api/search')).rejects.toThrow('Offline')
  })
})
