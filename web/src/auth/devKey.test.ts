import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchDevKey } from './devKey'

afterEach(() => {
  vi.restoreAllMocks()
  window.history.replaceState(null, '', '/')
})

describe('signing in by the link', () => {
  it('asks nothing for a page opened without a code', async () => {
    const fetched = vi.spyOn(globalThis, 'fetch')
    expect(await fetchDevKey()).toBeNull()
    expect(fetched).not.toHaveBeenCalled()
  })

  it('sends the code and takes it out of the address', async () => {
    window.history.replaceState(null, '', '/pool?lang=en#signin=abc')
    const fetched = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('the-key'))
    expect(await fetchDevKey()).toBe('the-key')
    expect(fetched.mock.calls[0][1]?.headers).toEqual({ 'x-signin-code': 'abc' })
    expect(window.location.href).not.toContain('abc')
    expect(window.location.search).toBe('?lang=en')
  })

  it('gives nothing when the server refuses the code', async () => {
    window.history.replaceState(null, '', '/#signin=old')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('', { status: 404 }))
    expect(await fetchDevKey()).toBeNull()
  })
})
