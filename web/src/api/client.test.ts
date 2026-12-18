import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, API_URL, ApiError, setAuthToken } from './client'

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
  setAuthToken(null)
})

describe('the API client', () => {
  it('lists the CVs of the pool', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply([{ pseudonym: 'C-1', characters: 9 }]))
    vi.stubGlobal('fetch', fetchMock)
    expect(await api.listCvs()).toEqual([{ pseudonym: 'C-1', characters: 9 }])
    expect(fetchMock).toHaveBeenCalledWith(`${API_URL}/cvs`, undefined)
  })

  it('sends a CV file as the body with its type', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ pseudonym: 'C-2' }))
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })
    expect(await api.uploadCvFile(file)).toEqual({ pseudonym: 'C-2' })
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(`${API_URL}/cvs/file`)
    expect(init.method).toBe('POST')
    expect(init.body).toBe(file)
    expect(init.headers).toEqual({ 'Content-Type': 'application/pdf' })
  })

  it('writes a pseudonym safely into the address', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ pseudonym: 'C-3', content: 'x' }))
    vi.stubGlobal('fetch', fetchMock)
    await api.readCv('C-3/../x')
    expect(fetchMock.mock.calls[0][0]).toBe(`${API_URL}/cvs/C-3%2F..%2Fx`)
  })

  it('reports an answer with an error as an ApiError with its detail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({ detail: 'too long' }, 413)))
    const error = await api.uploadCvFile(new File(['x'], 'a.pdf', { type: 'application/pdf' })).catch((e: unknown) => e)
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

describe('the API key of the approval endpoints', () => {
  const headersOf = (mock: ReturnType<typeof vi.fn>) =>
    (mock.mock.calls[0][1] as RequestInit | undefined)?.headers as
      | Record<string, string>
      | undefined

  it('goes with the approval calls and with no other call', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply([]))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    await api.listApprovals()
    expect(headersOf(fetchMock)?.Authorization).toBe('Bearer the-key')
    fetchMock.mockClear()
    await api.listCvs()
    await api.listPostings()
    expect(JSON.stringify(fetchMock.mock.calls)).not.toContain('the-key')
  })

  it('goes with the calls of the schedule that change it or ask for a free time, not with reading it', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    const hours = {
      work_start: '09:00',
      work_end: '18:00',
      lunch_start: '12:00',
      lunch_end: '13:00',
      timezone: '',
      work_days: [1, 2, 3, 4, 5],
      country: 'TR',
    }
    const day = { day: '2026-12-24', name: 'A', kind: 'holiday' as const, ends_at: null, official: false }
    const calls = [
      () => api.suggestSlot({ starts_at: '2026-12-01T10:00:00Z', minutes: 45 }),
      () => api.saveSchedule(hours),
      () => api.putSpecialDay(day),
      () => api.deleteSpecialDay('2026-12-24'),
    ]
    for (const call of calls) {
      fetchMock.mockClear()
      await call()
      expect(headersOf(fetchMock)?.Authorization).toBe('Bearer the-key')
    }
    fetchMock.mockClear()
    await api.readSchedule()
    expect(JSON.stringify(fetchMock.mock.calls)).not.toContain('the-key')
  })

  it('keeps the other headers of a call and never puts the key in the address', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply({ id: 1 }))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    await api.decide(1, true, 'Reviewer', 'ok')
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(`${API_URL}/approvals/1/decision`)
    expect(url).not.toContain('the-key')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    expect(JSON.parse(init.body as string)).toEqual({
      approve: true,
      approver: 'Reviewer',
      note: 'ok',
    })
  })

  it('is not sent when no key is set', async () => {
    const fetchMock = vi.fn().mockResolvedValue(reply([]))
    vi.stubGlobal('fetch', fetchMock)
    await api.listApprovals()
    expect(headersOf(fetchMock)).toBeUndefined()
  })

  it('reports a refused key as a 401', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply({ detail: 'the approval endpoints need the API token' }, 401)))
    setAuthToken('wrong')
    const error = await api.listApprovals().catch((e: unknown) => e)
    expect(error).toMatchObject({ status: 401 })
  })
})

describe('the identity of a candidate', () => {
  it('goes in encoded headers, never in the address', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['x'], 'cv.png', { type: 'image/png' })
    await api.uploadCvFile(file, { name: 'Zerrin Koç', email: '', phone: '532' })
    const [address, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(address).not.toContain('Zerrin')
    expect(init.headers).toEqual({
      'Content-Type': 'image/png',
      'X-Candidate-Name': 'Zerrin%20Ko%C3%A7',
      'X-Candidate-Phone': '532',
    })
  })

  it('is confirmed with the key', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    await api.confirmIdentity('C-1000', { name: 'Ada', email: '', phone: '' })
    const [address, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(address).toContain('/cvs/C-1000/identity')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer the-key')
    setAuthToken(null)
  })
})

describe('a newer CV that waits', () => {
  it('is read and decided with the key', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    await api.readPendingCv('C-1000')
    await api.decidePendingCv('C-1000', true)
    for (const [address, init] of fetchMock.mock.calls as [string, RequestInit][]) {
      expect(address).toContain('/cvs/C-1000/pending')
      expect((init.headers as Record<string, string>).Authorization).toBe('Bearer the-key')
    }
    setAuthToken(null)
  })

  it('reads the CV itself without the key', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    await api.readCv('C-1000')
    expect(fetchMock).toHaveBeenCalledWith(`${API_URL}/cvs/C-1000`, undefined)
    setAuthToken(null)
  })
})

describe('a model download', () => {
  it('is started with the key and followed without', async () => {
    const fetchMock = vi.fn().mockImplementation(async () => reply({}))
    vi.stubGlobal('fetch', fetchMock)
    setAuthToken('the-key')
    for (const role of ['model', 'ocr', 'embedding'] as const) {
      await api.startPull(role)
    }
    await api.readPulls()
    const calls = fetchMock.mock.calls as [string, RequestInit | undefined][]
    for (const [, init] of calls.slice(0, 3)) {
      expect((init?.headers as Record<string, string>).Authorization).toBe('Bearer the-key')
    }
    expect(calls[3][1]).toBeUndefined()
    setAuthToken(null)
  })
})
