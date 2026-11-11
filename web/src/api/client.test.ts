import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, API_URL, ApiError } from './client'

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => vi.unstubAllGlobals())

describe('the API client', () => {
  it('lists the CVs of the pool', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply([{ pseudonym: 'C-1', characters: 9 }]))
    vi.stubGlobal('fetch', fetchMock)
    expect(await api.listCvs()).toEqual([{ pseudonym: 'C-1', characters: 9 }])
    expect(fetchMock).toHaveBeenCalledWith(`${API_URL}/cvs`, undefined)
  })

  it('sends a CV as JSON text', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ pseudonym: 'C-2' }))
    vi.stubGlobal('fetch', fetchMock)
    expect(await api.uploadCv('some text')).toEqual({ pseudonym: 'C-2' })
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(`${API_URL}/cvs`)
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({ text: 'some text' })
  })

  it('writes a pseudonym safely into the address', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ pseudonym: 'C-3', content: 'x' }))
    vi.stubGlobal('fetch', fetchMock)
    await api.readCv('C-3/../x')
    expect(fetchMock.mock.calls[0][0]).toBe(`${API_URL}/cvs/C-3%2F..%2Fx`)
  })

  it('reports an answer with an error as an ApiError with its detail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({ detail: 'too long' }, 413)))
    const error = await api.uploadCv('x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 413, detail: 'too long', unreachable: false })
  })

  it('reports no answer at all as unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    const error = await api.listCvs().catch((e: unknown) => e)
    expect(error).toMatchObject({ status: 0, unreachable: true })
  })

  it('copes with an error answer that is not JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('boom', { status: 500, statusText: 'Server Error' })),
    )
    const error = await api.listCvs().catch((e: unknown) => e)
    expect(error).toMatchObject({ status: 500, detail: 'Server Error' })
  })
})
