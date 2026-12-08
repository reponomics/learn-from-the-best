export class ApiError extends Error {
  constructor(message: string, public readonly code?: string) { super(message) }
}

export async function request<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  const data: unknown = await response.json()
  if (!response.ok) {
    const message = data && typeof data === 'object' && 'error' in data && typeof data.error === 'string'
      ? data.error : ''
    const code = data && typeof data === 'object' && 'code' in data && typeof data.code === 'string' ? data.code : undefined
    throw new ApiError(message || `Request failed (${response.status}).`, code)
  }
  return data as T
}
